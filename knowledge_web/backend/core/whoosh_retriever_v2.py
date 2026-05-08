import os
import jieba
import hashlib
import shutil
from whoosh.index import create_in, open_dir
from whoosh.fields import Schema, TEXT, ID, STORED
from whoosh import scoring
from typing import List, Dict, Any
import json
import logging
import re
from .app_logger import setup_logger
from whoosh.qparser import MultifieldParser, OrGroup

# 将自定义 jieba 分词器定义为模块级类，避免在创建 schema 时出现不能 pickle 的本地类问题
try:
    from whoosh.analysis import Tokenizer, Token, LowercaseFilter

    class JiebaChineseTokenizer(Tokenizer):
        def __init__(self):
            # 确保 jieba 已初始化
            if not jieba.dt.initialized:
                jieba.initialize()

        def __call__(self, text, **kwargs):
            words = jieba.lcut(text)
            position = 0
            for word in words:
                if word.strip():
                    token = Token()
                    token.text = word
                    token.original = word
                    token.pos = position
                    token.startchar = position
                    token.endchar = position + len(word)
                    position += len(word)
                    yield token

    ANALYZER = JiebaChineseTokenizer() | LowercaseFilter()
    print('✓ 模块级自定义jieba分词器已就绪')
except Exception as _e:
    # 回退到标准分词器，确保模块可用
    from whoosh.analysis import StandardAnalyzer
    ANALYZER = StandardAnalyzer()
    print(f'⚠️ 创建模块级分词器失败，已回退到 StandardAnalyzer: {_e}')


class WhooshRetriever:
    """基于Whoosh的关键词检索引擎：专注于工程术语精确匹配"""

    def __init__(self, index_dir: str = "./whoosh_index"):
        self.index_dir = index_dir
        self.logger = setup_logger('retrieval_system.whoosh')
        
        # 工程术语模式（用于精确匹配）
        self.engineering_patterns = [
            # 发动机型号
            r'CA6DM3[-A-Z0-9]*', r'CA6DM2[-A-Z0-9]*', r'CA6DL3[-A-Z0-9]*', r'CA6DL2[-A-Z0-9]*',
            r'CA6DK[-A-Z0-9]*', r'CA6SM3[-A-Z0-9]*', r'CA4DB[-A-Z0-9]*', r'CA6GV[-A-Z0-9]*',
            # 变速箱型号
            r'CA12TA[-A-Z0-9]*', r'CA10TA[-A-Z0-9]*', r'CA9TB[-A-Z0-9]*', r'CA8TA[-A-Z0-9]*',
            # 车桥型号
            r'435[-A-Z0-9]*', r'457[-A-Z0-9]*', r'465[-A-Z0-9]*', r'500[-A-Z0-9]*',
            # 其他工程代码
             r'J6P[-A-Z0-9]*', r'J7P[-A-Z0-9]*', r'JH6[-A-Z0-9]*', r'JV6[-A-Z0-9]*',
            r'悍V[-A-Z0-9]*', r'鹰途[-A-Z0-9]*', r'途V[-A-Z0-9]*',
            # 国家标准
            r'GB/T\s*\d+[-A-Z0-9]*', r'QC/T\s*\d+[-A-Z0-9]*',
            # 其他常见工程编码
            r'[A-Z]{2}\d+[A-Z]*[-A-Z0-9]*',  # 类似CA6DM3的格式
            r'\d{3,}[A-Z]*[-A-Z0-9]*',     # 类似435、457的数字编码
            # 更通用的单个字母开头模式
            r'[A-Z]\d+[A-Z]*[-A-Z0-9]*'   # 匹配 P000511, A123B, X456CD 等
        ]
        self.engineering_regex = re.compile('|'.join(self.engineering_patterns))
        
        # 使用模块级 ANALYZER（已经在模块顶部创建），避免本地类导致的 pickle 问题
        try:
            self.schema = Schema(
                doc_id=ID(stored=True, unique=True),
                question=TEXT(stored=True, analyzer=ANALYZER),
                standard_answer=TEXT(stored=True, analyzer=ANALYZER),
                raw_content=TEXT(stored=True, analyzer=ANALYZER),
                header=TEXT(stored=True, analyzer=ANALYZER),
                file_source=TEXT(stored=True, analyzer=ANALYZER),
                image_url=STORED,
                label=TEXT(stored=True, analyzer=ANALYZER)
            )
            print('✓ 使用模块级分词器创建 Schema')
            self.logger.info('使用模块级分词器创建 Schema')
        except Exception as e:
            print(f'⚠️ 创建 Schema 时出错: {e}，使用默认 Schema')
            self.logger.error(f'创建 Schema 时出错: {e}，使用默认 Schema')
            self.schema = Schema(
                doc_id=ID(stored=True, unique=True),
                question=TEXT(stored=True),
                standard_answer=TEXT(stored=True),
                raw_content=TEXT(stored=True),
                header=TEXT(stored=True),
                file_source=TEXT(stored=True),
                image_url=STORED,
                label=TEXT(stored=True)
            )
            
        self.searcher = None
        self.index = None

        # 初始化jieba分词
        self._init_jieba()

    def _init_jieba(self):
        """初始化jieba分词器"""
        jieba.initialize()

    def _generate_doc_id(self, doc: Dict) -> str:
        """生成唯一文档ID"""
        # 如果文档已有doc_id，直接使用
        if doc.get('doc_id'):
            return str(doc['doc_id'])

        # 否则基于内容生成唯一hash
        content = f"{doc.get('question', '')}|{doc.get('standard_answer', '')}|{doc.get('raw_content', '')}"
        content_hash = hashlib.md5(content.encode('utf-8')).hexdigest()
        return f"doc_{content_hash}"

    def build_index(self, documents: List[Dict], overwrite: bool = True):
        """构建Whoosh索引"""
        # 处理索引目录
        self.logger.info(f'开始构建索引，文档数量: {len(documents)}, 覆盖模式: {overwrite}')
        if overwrite and os.path.exists(self.index_dir):
             self.logger.info(f'删除现有索引目录: {self.index_dir}')
             shutil.rmtree(self.index_dir)
        os.makedirs(self.index_dir, exist_ok=True)

        try:
            self.index = create_in(self.index_dir, self.schema)
            writer = self.index.writer()

            seen_ids = set()  # 用于检测重复ID
            duplicate_count = 0

            for doc in documents:
                doc_id = self._generate_doc_id(doc)

                # 检查重复ID
                if doc_id in seen_ids:
                    duplicate_count += 1
                    self.logger.warning(f'跳过重复文档 ID: {doc_id}')
                    continue

                seen_ids.add(doc_id)

                writer.add_document(
                    doc_id=doc_id,
                    question=doc.get('question', ''),
                    standard_answer=doc.get('standard_answer', ''),
                    raw_content=doc.get('raw_content', ''),
                    header=doc.get('header', ''),
                    file_source=doc.get('file_source', ''),
                    image_url=doc.get('image_url', ''),
                    label=doc.get('label', '')
                )

            writer.commit()
            print(f"✓ Whoosh索引构建完成，共索引 {len(documents) - duplicate_count} 个文档")
            self.logger.info(f'索引构建完成，共索引 {len(documents) - duplicate_count} 个文档')
            if duplicate_count > 0:
                print(f"⚠️  跳过 {duplicate_count} 个重复文档")
                self.logger.warning(f'跳过 {duplicate_count} 个重复文档')

        except Exception as e:
            print(f"❌ 索引构建失败: {e}")
            self.logger.error(f'索引构建失败: {e}', exc_info=True)
            raise

    def load_index(self):
        """加载已有索引"""
        try:
            if os.path.exists(self.index_dir):
                self.index = open_dir(self.index_dir)
                return True
            return False
        except Exception as e:
            print(f"❌ 索引加载失败: {e}")
            return False

    def extract_engineering_terms(self, text: str) -> List[str]:
        """从文本中提取工程术语"""
        if not text:
            return []
        
        # 使用正则表达式匹配工程术语
        matches = []

        for match in self.engineering_regex.finditer(text.upper()):
            matched_text = match.group()
            # 只保留纯英文和数字的部分（去除后面的汉字）
            clean_match = re.match(r'^[A-Z0-9/\s-]+', matched_text)
            if clean_match:
                matches.append(clean_match.group().strip())

        
        # 去重并返回
        return list(set(matches))

    def analyze_query(self, query: str) -> Dict[str, Any]:
        """
        分析查询问题，进行分词处理和工程术语识别
        Args:
            query: 原始查询问题
        Returns:
            包含分词结果和分析信息的字典
        """
        # print(f"🔍 开始分析查询: '{query}'")
        self.logger.debug(f'分析查询: "{query}"')
        
        # 提取工程术语
        engineering_terms = self.extract_engineering_terms(query)
        
        # 使用jieba进行分词
        exact_words = list(jieba.lcut(query))  # 精确模式
        search_words = list(jieba.lcut_for_search(query))  # 搜索引擎模式
        
        # 过滤停用词和标点符号，但保留工程术语
        stop_words = {'？', '?', '，', ',', '。', '.', '！', '!', '的', '了', '在', '是', '我', '有', '和', '就'}
        
        # 过滤时保留工程术语
        filtered_exact = []
        for word in exact_words:
            if word.strip() and (word not in stop_words or word in engineering_terms):
                filtered_exact.append(word)
        
        filtered_search = []
        for word in search_words:
            if word.strip() and (word not in stop_words or word in engineering_terms):
                filtered_search.append(word)
        
        analysis_result = {
            'original_query': query,
            'exact_words': exact_words,
            'search_words': search_words,
            'filtered_exact_words': filtered_exact,
            'filtered_search_words': filtered_search,
            'engineering_terms': engineering_terms,
            'tokenized_exact': ' '.join(filtered_exact),
            'tokenized_search': ' '.join(filtered_search)
        }
        
        print(f"📝 分词结果:")
        # print(f"   精确模式: {exact_words}")
        # print(f"   搜索模式: {search_words}")
        # print(f"   过滤后精确词: {filtered_exact}")
        print(f"   过滤后搜索词: {filtered_search}")
        print(f"   识别到的工程术语: {engineering_terms}")
        self.logger.debug(f'分词完成: 精确词={filtered_exact}, 搜索词={filtered_search}, 工程术语={engineering_terms}')
        
        return analysis_result

    def search_keywords(self, query: str,filter_label: str, top_k: int = 10, min_should_match_ratio: float = 0.3) -> List[Dict]:
        """
        关键词检索：专注于工程术语精确匹配
        
        Args:
            query: 查询问题
            filter_label: 过滤标签
            top_k: 返回结果数量
            min_should_match_ratio: 最小匹配比例 (0.0-1.0)
        """
        # print(f"\n🎯 开始关键词检索: '{query}', top_k: {top_k}, min_should_match: {min_should_match_ratio}, filter_label: {filter_label}")
        self.logger.info(f'开始关键词检索: "{query}", top_k: {top_k}, min_should_match: {min_should_match_ratio}, filter_label: {filter_label}')
        
        if not self.index:
            if not self.load_index():
                self.logger.error("索引未构建，请先调用build_index方法")
                raise ValueError("索引未构建，请先调用build_index方法")

        # 分析查询，提取工程术语
        analysis = self.analyze_query(query)
        engineering_terms = analysis['engineering_terms']
        
        # 如果有工程术语，优先进行精确匹配
        if engineering_terms:
            print(f"🔧 检测到工程术语: {engineering_terms}，进行精确匹配检索")
            exact_results = self._search_engineering_exact_match(engineering_terms, top_k, filter_label)
            if exact_results:
                print(f"✅ 找到 {len(exact_results)} 个工程术语精确匹配结果")
                return exact_results
            else:
                print("⚠️ 工程术语精确匹配无结果，进行普通关键词检索")
        
        # 普通关键词检索
        print("🔍 进行普通关键词检索")
        keyword_results = self._search_general_keywords(query, top_k, min_should_match_ratio, filter_label)
        print(f"✅ 找到 {len(keyword_results)} 个普通关键词检索结果")
        
        return keyword_results

    def _search_engineering_exact_match(self, 
                                    engineering_terms: List[str], 
                                    top_k: int,
                                    filter_label: str = None) -> List[Dict]:
        """
        工程术语精确匹配检索（短语匹配）
        
        Args:
            engineering_terms: 工程术语列表
            top_k: 返回数量
            filter_label: 过滤标签
        
        Returns:
            检索结果列表
        """
        try:
            if not self.index:
                return []
            
            with self.index.searcher(weighting=scoring.BM25F()) as searcher:
                exact_matches = []
                
                # 对每个工程术语进行搜索
                for term in engineering_terms:
                    # 创建精确匹配查询
                    from whoosh.qparser import QueryParser
                    query_parser = QueryParser("raw_content", self.index.schema)
                    parsed_query = query_parser.parse(f'"{term}"')
                    
                    # 搜索包含该术语的文档
                    results = searcher.search(parsed_query, limit=top_k * 2)
                    
                    for hit in results:
                        doc_id = hit.get('doc_id')
                        content = hit.get('raw_content', '')
                        label = hit.get('label','')
                        # 计算匹配分数
                        match_score = self._calculate_engineering_term_match_score([term], content)
                        print(match_score)
                        
                        # 检查是否已经添加过这个文档
                        existing = next((x for x in exact_matches if x['id'] == doc_id), None)
                        if existing:
                            # 如果已存在，取最高分数
                            existing['score'] = max(existing['score'], match_score)
                            existing['matched_terms'].extend([term])
                            existing['matched_terms'] = list(set(existing['matched_terms']))
                        else:
                            # 添加新结果
                            if match_score > 0.3 and hit.get('label','') == filter_label:
                                print(hit.get('label','') == filter_label)
                                exact_matches.append({
                                    'id': doc_id,
                                    'question': hit.get('question', ''),
                                    'standard_answer': hit.get('standard_answer', ''),
                                    'raw_content': content,
                                    'header': hit.get('header', ''),
                                    'file_source': hit.get('file_source', ''),
                                    'image_url': hit.get('image_url', ''),
                                    'label': label,
                                    'score': match_score,
                                    'type': 'exact_match',
                                    'matched_terms': [term]
                                })
                
                # 按匹配分数排序并取前top_k
                exact_matches.sort(key=lambda x: x['score'], reverse=True)
                
                # 添加排名
                for i, result in enumerate(exact_matches[:top_k], 1):
                    result['rank'] = i
                
                print(f"🔧 工程术语精确匹配完成: 找到 {len(exact_matches)} 条, 返回 {min(top_k, len(exact_matches))} 条")
                return exact_matches[:top_k]
                
        except Exception as e:
            print(f"❌ 工程术语精确匹配失败: {str(e)}")
            import traceback
            traceback.print_exc()
            return []

    def _search_general_keywords(self, 
                                query: str, 
                                top_k: int,
                                min_should_match_ratio: float = 0.3,
                                filter_label: str = None) -> List[Dict]:
        """
        普通关键词检索（使用Whoosh BM25算法）
        
        Args:
            query: 查询字符串
            top_k: 返回数量
            min_should_match_ratio: 最小匹配比例
            filter_label: 过滤标签
        
        Returns:
            检索结果列表
        """
        try:
            if not self.index:
                return []
            
            with self.index.searcher(weighting=scoring.BM25F()) as searcher:
                # 使用多字段解析器
                searchable_fields = ["question", "standard_answer", "raw_content", "header", "file_source", "label"]
                field_weights = {"question": 2.0, "standard_answer": 1.5, "raw_content": 1.5, "header": 1.0, "file_source": 0, "label": 0}
                
                from whoosh.qparser import OrGroup
                query_parser = MultifieldParser(
                    searchable_fields,
                    self.index.schema,
                    group=OrGroup,
                    fieldboosts=field_weights
                )
                
                # 预处理查询
                processed_query = self._preprocess_query(query)
                
                # 解析查询
                parsed_query = query_parser.parse(processed_query)
                
                # 执行搜索
                results = searcher.search(parsed_query, limit=top_k * 2)
                
                keyword_results = []
                for hit in results:
                    # 计算查询覆盖率
                    query_terms = processed_query.split()
                    doc_text = (
                        f"{hit.get('question', '')} "
                        # f"{hit.get('standard_answer', '')} "
                        # f"{hit.get('raw_content', '')} "
                        # f"{hit.get('header', '')} "
                        # f"{hit.get('file_source', '')} "
                        # f"{hit.get('label', '')} "
                    ).lower()
                    
                    matched_terms = [term for term in query_terms if term.lower() in doc_text]
                    coverage = len(matched_terms) / len(query_terms) if query_terms else 0
                    
                    # 应用最小匹配比例阈值
                    if coverage >= min_should_match_ratio and hit.get('label','') == filter_label:
                        keyword_results.append({
                            'id': hit.get('doc_id'),
                            'question': hit.get('question', ''),
                            'standard_answer': hit.get('standard_answer', ''),
                            'raw_content': hit.get('raw_content', ''),
                            'header': hit.get('header', ''),
                            'file_source': hit.get('file_source', ''),
                            'image_url': hit.get('image_url', ''),
                            'label': hit.get('label', ''),
                            'score': hit.score * coverage,  # 结合BM25分数和覆盖率
                            'bm25_score': hit.score,
                            'coverage': coverage,
                            'type': 'bm25_keyword',
                            'rank': 0  # 稍后设置
                        })
                
                # 按分数排序并取前top_k
                keyword_results.sort(key=lambda x: x['score'], reverse=True)
                
                # 添加排名
                for i, result in enumerate(keyword_results[:top_k], 1):
                    result['rank'] = i
                
                print(f"🔍 普通关键词检索完成: 找到 {len(keyword_results)} 条结果")
                return keyword_results[:top_k]
                
        except Exception as e:
            print(f"❌ 普通关键词检索失败: {str(e)}")
            import traceback
            traceback.print_exc()
            return []

    def _calculate_engineering_term_match_score(self, 
                                            engineering_terms: List[str], 
                                            content: str) -> float:
        """
        计算工程术语匹配分数（基于Elasticsearch的短语匹配逻辑）
        
        分数计算策略：
        1. 精确短语匹配：权重最高
        2. 术语邻近匹配：权重中等
        3. 术语出现频率：权重较低
        """
        if not content or not engineering_terms:
            return 0.0
        
        content_lower = content.lower()
        scores = []
        
        for term in engineering_terms:
            term_lower = term.lower()
            
            # 1. 精确短语匹配（最高分）
            if term_lower in content_lower:
                # 检查是否是独立的术语（不是其他词的一部分）
                pattern = r'\b' + re.escape(term_lower) + r'\b'
                if re.search(pattern, content_lower):
                    scores.append(1.0)  # 精确匹配
                else:
                    scores.append(0.8)  # 部分匹配
            
            # 2. 拆分术语（如"涡轮增压"拆分为"涡轮"和"增压"）
            elif len(term_lower) > 2:  # 长度大于2的才拆分
                # 尝试按字符拆分中文术语
                if self._is_chinese(term_lower):
                    # 对于2-4字术语，尝试部分匹配
                    if len(term_lower) <= 4:
                        matched_chars = 0
                        for char in term_lower:
                            if char in content_lower:
                                matched_chars += 1
                        if matched_chars >= len(term_lower) - 1:  # 允许缺一个字
                            scores.append(0.6 * (matched_chars / len(term_lower)))
                else:
                    # 英文术语：按空格拆分
                    term_words = term_lower.split()
                    if len(term_words) > 1:
                        matched_words = sum(1 for word in term_words if word in content_lower)
                        if matched_words == len(term_words):  # 所有单词都出现
                            scores.append(0.7)  # 所有单词都出现但不是短语
                        elif matched_words >= len(term_words) - 1:  # 允许缺一个单词
                            scores.append(0.5 * (matched_words / len(term_words)))
        
        # 如果没有匹配到任何术语
        if not scores:
            return 0.0
        
        # 计算平均分，但最高匹配给予更高权重
        max_score = max(scores)
        avg_score = sum(scores) / len(scores)
        
        # 综合分数：最大分占70%，平均分占30%
        final_score = (max_score * 0.7) + (avg_score * 0.3)
        
        # 考虑术语密度
        term_density = len([t for t in engineering_terms if t.lower() in content_lower]) / len(engineering_terms)
        final_score = final_score * (0.7 + 0.3 * term_density)  # 密度影响
        
        return min(final_score, 1.0)  # 确保不超过1.0

    def _get_matched_terms(self, engineering_terms: List[str], content: str) -> List[str]:
        """
        获取匹配到的工程术语列表
        """
        matched = []
        content_lower = content.lower()
        
        for term in engineering_terms:
            term_lower = term.lower()
            pattern = r'\b' + re.escape(term_lower) + r'\b'
            if re.search(pattern, content_lower):
                matched.append(term)
        
        return matched

    def _preprocess_query(self, query: str) -> str:
        """
        预处理查询字符串
        """
        if not query:
            return ""
        
        # 1. 转换为小写
        query = query.lower()
        
        # 2. 移除标点符号（保留中文和英文）
        import re
        query = re.sub(r'[^\w\u4e00-\u9fff\s]', ' ', query)
        
        # 3. 移除多余空格
        query = re.sub(r'\s+', ' ', query).strip()
        
        # 4. 移除停用词（可选）
        stop_words = {"的", "了", "在", "是", "和", "与", "或", "有", "对", "就", "也"}
        words = query.split()
        filtered_words = [word for word in words if word not in stop_words]
        
        return ' '.join(filtered_words)

    def _bm25_search(self, 
                    query: str, 
                    documents: List[str],
                    doc_ids: List[str],
                    metadatas: List[Dict],
                    top_k: int,
                    min_should_match_ratio: float = 0.3) -> List[Dict]:
        """
        基于BM25算法的关键词检索
        
        实现类似Elasticsearch的BM25评分
        """
        try:
            from rank_bm25 import BM25Okapi
            
            # 对文档进行分词
            tokenized_docs = []
            for doc in documents:
                if self._is_chinese(doc):
                    # 中文分词
                    import jieba
                    tokens = list(jieba.cut_for_search(doc))
                else:
                    # 英文分词：小写 + 移除标点
                    import re
                    doc_clean = re.sub(r'[^\w\s]', ' ', doc.lower())
                    tokens = doc_clean.split()
                tokenized_docs.append(tokens)
            
            # 创建BM25模型
            bm25 = BM25Okapi(tokenized_docs)
            
            # 对查询进行分词
            if self._is_chinese(query):
                import jieba
                query_tokens = list(jieba.cut_for_search(query))
            else:
                import re
                query_clean = re.sub(r'[^\w\s]', ' ', query.lower())
                query_tokens = query_clean.split()
            
            if not query_tokens:
                return []
            
            # 计算BM25分数
            doc_scores = bm25.get_scores(query_tokens)
            
            # 构建结果
            results = []
            for i, score in enumerate(doc_scores):
                if score > 0:  # 只返回有分数的
                    # 计算查询词覆盖率
                    query_coverage = self._calculate_query_coverage(query_tokens, tokenized_docs[i])
                    
                    # 综合分数：BM25分数 * 查询覆盖率
                    final_score = score * query_coverage
                    
                    # 应用最小匹配比例阈值
                    if query_coverage >= min_should_match_ratio:
                        results.append({
                            'id': doc_ids[i],
                            'question': metadatas[i]['question'] if metadatas and i < len(metadatas) else {},
                            'standard_answer': metadatas[i]['standard_answer'] if metadatas and i < len(metadatas) else {},
                            'raw_content': metadatas[i]['raw_content'] if metadatas and i < len(metadatas) else {},
                            'header': metadatas[i]['header'] if metadatas and i < len(metadatas) else {},
                            'file_source': metadatas[i]['file_source'] if metadatas and i < len(metadatas) else {},
                            'image_url': metadatas[i]['image_url'] if metadatas and i < len(metadatas) else {},
                            'score': float(final_score),
                            'bm25_score': float(score),
                            'coverage': float(query_coverage),
                            'type': 'bm25_keyword',
                            'rank': 0  # 稍后排序
                        })
            
            # 按分数排序并取前top_k
            results.sort(key=lambda x: x['score'], reverse=True)
            
            # 添加排名
            for i, result in enumerate(results[:top_k], 1):
                result['rank'] = i
            
            return results[:top_k]
            
        except ImportError:
            print("⚠️ 未安装rank_bm25库，使用简单文本匹配")
            return self._simple_text_match(query, documents, doc_ids, metadatas, top_k)
        except Exception as e:
            print(f"❌ BM25搜索失败: {str(e)}")
            return []

    def _calculate_query_coverage(self, query_tokens: List[str], doc_tokens: List[str]) -> float:
        """
        计算查询词覆盖率
        """
        if not query_tokens or not doc_tokens:
            return 0.0
        
        doc_token_set = set(doc_tokens)
        matched_tokens = sum(1 for token in query_tokens if token in doc_token_set)
        
        return matched_tokens / len(query_tokens)

    def _simple_text_match(self, query: str, documents: List[str], doc_ids: List[str], 
                        metadatas: List[Dict], top_k: int) -> List[Dict]:
        """
        简单的文本匹配（BM25备用方案）
        """
        results = []
        query_lower = query.lower()
        
        for i, doc in enumerate(documents):
            doc_lower = doc.lower()
            
            # 计算Jaccard相似度
            query_words = set(query_lower.split())
            doc_words = set(doc_lower.split())
            
            if not query_words:
                continue
                
            intersection = query_words.intersection(doc_words)
            if not intersection:
                continue
                
            jaccard = len(intersection) / len(query_words.union(doc_words))
            coverage = len(intersection) / len(query_words)
            
            # 综合分数
            score = (jaccard * 0.4) + (coverage * 0.6)
            
            results.append({
                'id': doc_ids[i],
                'content': doc,
                'metadata': metadatas[i] if metadatas and i < len(metadatas) else {},
                'score': float(score),
                'type': 'simple_match',
                'rank': 0
            })
        
        # 排序并取前top_k
        results.sort(key=lambda x: x['score'], reverse=True)
        for i, result in enumerate(results[:top_k], 1):
            result['rank'] = i
        
        return results[:top_k]

    def _is_chinese(self, text: str) -> bool:
        """
        判断文本是否主要是中文
        """
        import re
        if not text:
            return False
        chinese_chars = re.findall(r'[\u4e00-\u9fff]', text)
        chinese_ratio = len(chinese_chars) / len(text)
        return chinese_ratio > 0.3

    def _count_matched_terms(self, hit, terms: List[str], fields: List[str]) -> int:
        """
        计算文档中匹配的术语数量
        """
        matched_count = 0
        
        # 合并所有搜索字段的内容
        content = ""
        for field in fields:
            field_content = hit.get(field, '')
            if field_content:
                content += " " + str(field_content).lower()
        
        # 检查每个术语是否在内容中出现
        for term in terms:
            if term.lower() in content:
                matched_count += 1
        
        return matched_count

    def _calculate_exact_engineering_match(self, hit, engineering_terms: List[str]) -> float:
        """
        计算工程术语精确匹配度
        """
        if not engineering_terms:
            return 0.0
        
        # 合并question和raw_content内容
        content = f"{hit.get('question', '')} {hit.get('raw_content', '')}".upper()
        
        exact_matches = 0
        
        for term in engineering_terms:
            # 精确匹配：术语在内容中作为完整单词出现
            exact_pattern = r'\b' + re.escape(term.upper()) + r'\b'
            if re.search(exact_pattern, content):
                exact_matches += 1
        
        # 精确匹配比例
        exact_ratio = exact_matches / len(engineering_terms) if engineering_terms else 0
        
        # 完全精确匹配奖励
        if exact_matches == len(engineering_terms):
            exact_ratio = 1.5  # 完全精确匹配奖励50%
        
        return min(exact_ratio, 1.5)  # 最高1.5分

    def get_index_info(self):
        """获取索引信息"""
        if not self.index:
            if not self.load_index():
                return "索引未加载"

        try:
            with self.index.searcher() as searcher:
                doc_count = searcher.doc_count()
                fields = list(self.schema.names())
                return f"文档数量: {doc_count}, 字段: {fields}"
        except Exception as e:
            return f"获取索引信息失败: {e}"

    def debug_field_content(self, field_name: str, sample_size: int = 5):
        """调试指定字段的内容"""
        if not self.index:
            if not self.load_index():
                print("❌ 索引未加载")
                return
        
        try:
            with self.index.searcher() as searcher:
                all_docs = list(searcher.documents())
                print(f"📚 字段 '{field_name}' 的样本文档内容:")
                
                count = 0
                for doc in all_docs:
                    field_content = doc.get(field_name, '')
                    if field_content and field_content.strip():
                        print(f"【文档 {count+1}】{field_name}: {field_content[:100]}...")
                        count += 1
                        if count >= sample_size:
                            break
                
                if count == 0:
                    print(f"⚠️ 字段 '{field_name}' 没有有效内容")
                    
        except Exception as e:
            print(f"❌ 调试字段内容失败: {e}")