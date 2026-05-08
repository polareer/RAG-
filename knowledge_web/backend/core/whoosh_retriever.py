import os
import jieba
import hashlib
import shutil
from whoosh.index import create_in, open_dir
from whoosh.fields import Schema, TEXT, ID, STORED
from whoosh.qparser import QueryParser, MultifieldParser
from whoosh import scoring
from typing import List, Dict, Any
import json
import logging
from .app_logger import setup_logger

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
    """基于Whoosh的统一检索引擎：支持字段合并检索、多策略融合和重排序"""

    def __init__(self, index_dir: str = "./whoosh_index"):
        self.index_dir = index_dir
        self.logger = setup_logger('retrieval_system.whoosh')
        
        # 使用模块级 ANALYZER（已经在模块顶部创建），避免本地类导致的 pickle 问题
        try:
            self.schema = Schema(
                doc_id=ID(stored=True, unique=True),
                question=TEXT(stored=True, analyzer=ANALYZER),
                standard_answer=TEXT(stored=True, analyzer=ANALYZER),
                raw_content=TEXT(stored=True, analyzer=ANALYZER),
                header=TEXT(stored=True, analyzer=ANALYZER),
                file_source=TEXT(stored=True, analyzer=ANALYZER),
                image_url=STORED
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
                image_url=STORED
            )
            
        self.searcher = None
        self.index = None

        # 初始化jieba分词
        self._init_jieba()

    def _init_jieba(self):
        """初始化jieba分词器"""
        jieba.initialize()

    def get_analyzer(self):
        """已废弃，现在在 __init__ 中直接创建分词器"""
        pass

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
                    image_url=doc.get('image_url', '')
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

    def analyze_query(self, query: str) -> Dict[str, Any]:
        """
        分析查询问题，进行分词处理
        Args:
            query: 原始查询问题
        Returns:
            包含分词结果和分析信息的字典
        """
        print(f"🔍 开始分析查询: '{query}'")
        self.logger.debug(f'分析查询: "{query}"')
        
        # 使用jieba进行分词
        exact_words = list(jieba.lcut(query))  # 精确模式
        search_words = list(jieba.lcut_for_search(query))  # 搜索引擎模式
        
        # 过滤停用词和标点符号
        stop_words = {'？', '?', '，', ',', '。', '.', '！', '!', '的', '了', '在', '是', '我', '有', '和', '就'}
        filtered_exact = [word for word in exact_words if word.strip() and word not in stop_words]
        filtered_search = [word for word in search_words if word.strip() and word not in stop_words]
        
        analysis_result = {
            'original_query': query,
            'exact_words': exact_words,
            'search_words': search_words,
            'filtered_exact_words': filtered_exact,
            'filtered_search_words': filtered_search,
            'tokenized_exact': ' '.join(filtered_exact),
            'tokenized_search': ' '.join(filtered_search)
        }
        
        print(f"📝 分词结果:")
        print(f"   精确模式: {exact_words}")
        print(f"   搜索模式: {search_words}")
        print(f"   过滤后精确词: {filtered_exact}")
        print(f"   过滤后搜索词: {filtered_search}")
        self.logger.debug(f'分词完成: 精确词={filtered_exact}, 搜索词={filtered_search}')
        
        return analysis_result

    def unified_search(self, query: str, top_k: int = 10, 
                      weights: Dict[str, float] = None) -> List[Dict]:
        """
        统一检索：结合字段合并检索、关键词检索和重排序
        
        Args:
            query: 查询问题
            top_k: 最终返回结果数量
            weights: 各检索方法的权重
                - combined_fields: 字段合并检索权重 (默认0.5)
                - keyword: 关键词检索权重 (默认0.3)
                - priority: 优先级检索权重 (默认0.2)
        """
        weights = {
            'combined_fields': 0.4,
            'keyword': 0.4,
            'priority': 0.2
        }
        
        self.logger.info(f'开始统一检索: "{query}", top_k: {top_k}, 权重: {weights}')
        print(f"\n🎯 开始统一检索: '{query}'")
        
        if not self.index:
            if not self.load_index():
                self.logger.error("索引未构建，请先调用build_index方法")
                raise ValueError("索引未构建，请先调用build_index方法")

        all_results = []
        
        # 1. 字段合并检索
        if weights.get('combined_fields', 0) > 0:
            print("🔍 第一阶段: 字段合并检索")
            combined_results = self._search_combined_fields(query, top_k * 3)
            self._apply_weight(combined_results, weights['combined_fields'])
            all_results.extend(combined_results)
            print(f"   ✅ 找到 {len(combined_results)} 个结果")

        # 2. 传统关键词检索
        if weights.get('keyword', 0) > 0:
            print("🔍 第二阶段: 传统关键词检索")
            keyword_results = self._search_keyword_fields(query, top_k * 2)
            self._apply_weight(keyword_results, weights['keyword'])
            all_results.extend(keyword_results)
            print(f"   ✅ 找到 {len(keyword_results)} 个结果")

        # 3. 优先级检索（原有逻辑）
        if weights.get('priority', 0) > 0:
            print("🔍 优先级检索")
            priority_results = self._search_with_priority_strategy(query, top_k * 2)
            self._apply_weight(priority_results, weights['priority'])
            all_results.extend(priority_results)
            print(f"   ✅ 找到 {len(priority_results)} 个结果")

        # 4. 去重
        unique_results = self._deduplicate_results(all_results)
        print(f"📊 去重后总结果数: {len(unique_results)}")

        # 5. 重排序
        print("🔍 第四阶段: 重排序")
        final_results = self._rerank_results(query, unique_results, top_k)
        
        print(f"🎉 统一检索完成: 返回 {len(final_results)} 个最终结果")
        self.logger.info(f'统一检索完成: 查询="{query}", 返回 {len(final_results)} 个结果')
        
        return final_results

    def _search_combined_fields(self, query: str, top_k: int = 10) -> List[Dict]:
        """
        字段合并检索：将header、file_source、question合并检索
        """
        if not self.index:
            return []

        try:
            with self.index.searcher(weighting=scoring.BM25F()) as searcher:
                # 对查询进行分词处理
                analysis = self.analyze_query(query)
                filtered_terms = analysis['filtered_search_words']
                
                if not filtered_terms:
                    return []
                
                # 在多个字段中搜索
                searchable_fields = ["header", "file_source", "question", "standard_answer"]
                query_parser = MultifieldParser(searchable_fields, self.index.schema)
                
                parsed_query = query_parser.parse(" ".join(filtered_terms))
                results = searcher.search(parsed_query, limit=top_k * 2)
                
                print(f"🔍 字段合并检索初步结果: {len(results)} 个候选文档")
                print(results)
                
                # 增强匹配度计算
                enhanced_results = []
                for hit in results:
                    # 合并关键字段内容
                    combined_content = (
                        f"{hit.get('header', '')} "
                        f"{hit.get('file_source', '')} "
                        f"{hit.get('question', '')}"
                    )
                    
                    # 计算合并字段匹配度
                    combined_score = self._calculate_combined_match_score(combined_content, filtered_terms)
                    
                    # 计算字段覆盖度
                    field_coverage = self._calculate_field_coverage(hit, searchable_fields)
                    
                    # 增强分数
                    enhanced_score = hit.score * (1.0 + combined_score * 0.3 + field_coverage * 0.2)
                    
                    enhanced_results.append({
                        'hit': hit,
                        'enhanced_score': enhanced_score,
                        'combined_score': combined_score,
                        'field_coverage': field_coverage,
                        'original_score': hit.score
                    })
                
                # 按增强分数排序
                enhanced_results.sort(key=lambda x: x['enhanced_score'], reverse=True)
                final_hits = [item['hit'] for item in enhanced_results[:top_k]]
                
                # 更新分数
                for i, (item, hit) in enumerate(zip(enhanced_results[:top_k], final_hits)):
                    hit.score = item['enhanced_score']
                
                # 格式化结果
                formatted_results = []
                for hit in final_hits:
                    formatted_results.append({
                        'doc_id': hit['doc_id'],
                        'question': hit['question'],
                        'standard_answer': hit['standard_answer'],
                        'raw_content': hit['raw_content'],
                        'header': hit['header'],
                        'file_source': hit['file_source'],
                        'image_url': hit['image_url'],
                        'score': hit.score,
                        'retrieval_type': 'combined_fields',
                        'search_fields': searchable_fields
                    })
                
                return formatted_results
                
        except Exception as e:
            print(f"❌ 字段合并检索失败: {e}")
            self.logger.error(f"字段合并检索失败: {e}")
            return []

    def _search_keyword_fields(self, query: str, top_k: int = 10) -> List[Dict]:
        """
        传统关键词检索：在question,standard_answer,raw_content字段中搜索
        """
        if not self.index:
            return []

        try:
            with self.index.searcher(weighting=scoring.BM25F()) as searcher:
                fields = ["question", "standard_answer", "raw_content"]
                query_parser = MultifieldParser(fields, self.index.schema)
                parsed_query = query_parser.parse(query)

                results = searcher.search(parsed_query, limit=top_k)
                print(f"🔍 传统关键词检索: 查询='{query}', 找到 {len(results)} 个结果")
                print(results)

                formatted_results = []
                for hit in results:
                    formatted_results.append({
                        'doc_id': hit['doc_id'],
                        'question': hit['question'],
                        'standard_answer': hit['standard_answer'],
                        'raw_content': hit['raw_content'],
                        'header': hit['header'],
                        'file_source': hit['file_source'],
                        'image_url': hit['image_url'],
                        'score': hit.score,
                        'retrieval_type': 'keyword',
                        'search_fields': fields
                    })

                return formatted_results

        except Exception as e:
            print(f"❌ 传统关键词检索失败: {e}")
            return []

    def _search_with_priority_strategy(self, query: str, top_k: int = 10) -> List[Dict]:
        """
        优先级检索策略（原有逻辑）
        """
        analysis = self.analyze_query(query)
        
        # 如果没有有效关键词，直接返回空结果
        if not analysis['filtered_search_words']:
            return []

        # 首先在file_source,header中进行权重搜索
        source_header_results = self._search_source_header_fields(
            analysis['tokenized_search'], 
            analysis['filtered_search_words'],
            top_k
        )
        
        if source_header_results:
            for result in source_header_results:
                result['search_stage'] = 'source_header_boost'
            return source_header_results
        
        # 如果在file_source,header中检索不到，则在其他字段中进行关键词检索
        content_results = self._search_content_fields_with_min_match(
            analysis['tokenized_search'], 
            analysis['filtered_search_words'],
            top_k
        )
        
        if content_results:
            for result in content_results:
                result['search_stage'] = 'content_keyword'
            return content_results
        
        return []

    def _calculate_combined_match_score(self, combined_content: str, query_terms: List[str]) -> float:
        """计算在合并字段中的匹配度"""
        if not combined_content or not query_terms:
            return 0.0
        
        content_lower = combined_content.lower()
        matched_terms = 0
        
        for term in query_terms:
            if term in content_lower:
                matched_terms += 1
        
        # 计算匹配比例
        match_ratio = matched_terms / len(query_terms) if query_terms else 0
        
        # 核心关键词额外加分
        core_keywords = ['重卡', '轻卡', 'J6', 'J7', '发动机', '保用', '保修', '标准']
        core_bonus = 1.0
        for keyword in core_keywords:
            if keyword in content_lower:
                core_bonus *= 1.15  # 每个核心关键词加成15%
        
        return min(match_ratio * core_bonus, 1.0)

    def _calculate_field_coverage(self, hit, fields: List[str]) -> float:
        """计算字段覆盖度"""
        coverage = 0.0
        for field in fields:
            if hit.get(field) and hit.get(field).strip():
                coverage += 0.2  # 每个有内容的字段加0.2分
        
        return min(coverage, 1.0)

    def _apply_weight(self, results: List[Dict], weight: float):
        """应用权重到结果分数"""
        for result in results:
            result['score'] = result['score'] * weight
            result['retrieval_weight'] = weight

    def _deduplicate_results(self, results: List[Dict]) -> List[Dict]:
        """结果去重"""
        seen_ids = set()
        unique_results = []
        
        for result in results:
            doc_id = result.get('doc_id')
            if doc_id not in seen_ids:
                seen_ids.add(doc_id)
                unique_results.append(result)
        
        return unique_results

    def _rerank_results(self, query: str, candidates: List[Dict], top_k: int = 10) -> List[Dict]:
        """基于规则的重排序"""
        query_terms = set(query.split())
        
        for candidate in candidates:
            # 计算内容相关性
            relevance_score = self._calculate_relevance_score(candidate, query_terms)
            
            # 计算字段重要性
            field_importance = self._calculate_field_importance(candidate)
            
            # 计算核心关键词匹配度
            keyword_match = self._calculate_keyword_match(candidate, query)
            
            # 最终分数 = 原始分数 * 0.4 + 相关性 * 0.3 + 字段重要性 * 0.2 + 关键词匹配 * 0.1
            candidate['final_score'] = (
                candidate.get('score', 0) * 0.4 +
                relevance_score * 0.3 +
                field_importance * 0.2 +
                keyword_match * 0.1
            )
            
            # 保存评分详情（用于调试）
            candidate['score_breakdown'] = {
                'original_score': candidate.get('score', 0),
                'relevance_score': relevance_score,
                'field_importance': field_importance,
                'keyword_match': keyword_match
            }
        
        # 按最终分数排序
        reranked_results = sorted(candidates, key=lambda x: x['final_score'], reverse=True)
        
        # 显示重排序详情
        print("📊 重排序详情:")
        for i, result in enumerate(reranked_results[:3]):
            breakdown = result.get('score_breakdown', {})
            print(f"   结果{i+1}: 最终分数={result['final_score']:.4f}, "
                  f"原始={breakdown.get('original_score', 0):.4f}, "
                  f"相关性={breakdown.get('relevance_score', 0):.2f}, "
                  f"字段={breakdown.get('field_importance', 0):.2f}, "
                  f"关键词={breakdown.get('keyword_match', 0):.2f}")
        
        return reranked_results[:top_k]

    def _calculate_relevance_score(self, candidate: Dict, query_terms: set) -> float:
        """计算内容相关性分数"""
        content = (
            f"{candidate.get('question', '')} "
            f"{candidate.get('header', '')} "
            f"{candidate.get('file_source', '')} "
            f"{candidate.get('standard_answer', '')}"
        ).lower()
        
        content_terms = set(content.split())
        overlap = len(query_terms & content_terms)
        
        return overlap / len(query_terms) if query_terms else 0

    def _calculate_field_importance(self, candidate: Dict) -> float:
        """计算字段重要性分数"""
        score = 0.0
        
        # header字段很重要
        if candidate.get('header'):
            header_content = candidate['header'].lower()
            score += 0.3
            # 核心关键词在header中出现额外加分
            if any(keyword in header_content for keyword in ['重卡', 'J6', '保用', '标准']):
                score += 0.2
        
        # file_source包含重要信息
        if candidate.get('file_source'):
            file_content = candidate['file_source'].lower()
            score += 0.3
            if any(keyword in file_content for keyword in ['重卡', 'J6', '保用']):
                score += 0.2
        
        # question字段
        if candidate.get('question'):
            score += 0.2
        
        return min(score, 1.0)

    def _calculate_keyword_match(self, candidate: Dict, query: str) -> float:
        """计算核心关键词匹配度"""
        query_lower = query.lower()
        candidate_content = (
            f"{candidate.get('header', '')} "
            f"{candidate.get('file_source', '')}"
        ).lower()
        
        # 检查核心关键词匹配
        core_keywords = ['重卡', '轻卡', '发动机', '保用', '标准', 'J6', 'J7']
        matched_keywords = 0
        
        for keyword in core_keywords:
            if keyword in query_lower and keyword in candidate_content:
                matched_keywords += 1
        
        return matched_keywords / len(core_keywords) if core_keywords else 0

    # 保留原有的检索方法（向后兼容）
    def search_with_priority_strategy(self, query: str, top_k: int = 10) -> List[Dict]:
        """向后兼容：优先级检索策略"""
        return self.unified_search(query, top_k, weights={'priority': 1.0})

    def search_multiple_fields(self, query: str, top_k: int = 10) -> List[Dict]:
        """向后兼容：多字段关键词检索"""
        return self.unified_search(query, top_k, weights={'keyword': 1.0})

    # 原有的内部方法保持不变
    def _search_source_header_fields(self, tokenized_query: str, query_terms: List[str], top_k: int = 10, min_match_ratio: float = 0.3) -> List[Dict]:
        """源文件和标题字段搜索（原有逻辑）"""
        # 保持原有实现不变
        if not self.index:
            return []

        try:
            with self.index.searcher(weighting=scoring.BM25F()) as searcher:
                searchable_fields = ["file_source", "header", "question"]
                field_weights = {"file_source": 2.0, "header": 2.0, "question": 0.5}
                
                filtered_terms = [term for term in query_terms if len(term) > 1]
                if not filtered_terms:
                    return []
                
                min_required_terms = max(1, int(len(filtered_terms) * min_match_ratio))
                
                from whoosh.qparser import OrGroup
                query_parser = MultifieldParser(
                    searchable_fields,
                    self.index.schema,
                    group=OrGroup,
                    fieldboosts=field_weights
                )
                
                parsed_query = query_parser.parse(" ".join(filtered_terms))
                all_candidates = searcher.search(parsed_query, limit=top_k * 3)
                
                filtered_results = []
                for hit in all_candidates:
                    doc_text = (
                        f"{hit.get('file_source', '')} "
                        f"{hit.get('header', '')} "
                        f"{hit.get('question', '')} "
                        f"{hit.get('standard_answer', '')} "
                        f"{hit.get('raw_content', '')}"
                    ).lower()
                    
                    matched_terms = [term for term in filtered_terms if term.lower() in doc_text]
                    match_count = len(matched_terms)
                    match_ratio = match_count / len(filtered_terms)
                    
                    if match_count >= min_required_terms:
                        match_bonus = 0.5 + 0.5 * match_ratio
                        core_bonus = self._calculate_core_keyword_bonus(hit, filtered_terms)
                        total_bonus = match_bonus * core_bonus
                        
                        hit.score = hit.score * total_bonus
                        
                        filtered_results.append({
                            'hit': hit,
                            'match_count': match_count,
                            'match_ratio': match_ratio,
                            'matched_terms': matched_terms,
                            'core_bonus': core_bonus
                        })
                
                filtered_results.sort(key=lambda x: x['hit'].score, reverse=True)
                final_results = [item['hit'] for item in filtered_results[:top_k]]
                
                return self._format_source_header_results(final_results, field_weights, filtered_results[:len(final_results)])
                
        except Exception as e:
            print(f"❌ 源文件和标题权重检索失败: {e}")
            return []

    def _search_content_fields_with_min_match(self, tokenized_query: str, query_terms: List[str], top_k: int = 10, min_match_ratio: float = 0.2) -> List[Dict]:
        """内容字段搜索（原有逻辑）"""
        # 保持原有实现不变
        if not self.index:
            return []

        try:
            with self.index.searcher(weighting=scoring.BM25F()) as searcher:
                searchable_fields = ["question", "standard_answer", "raw_content", "header", "file_source"]
                field_weights = {"question": 2.0, "standard_answer": 1.5, "raw_content": 1.0, "header": 1.2, "file_source": 1.2}
                
                filtered_terms = [term for term in query_terms if len(term) > 1]
                if not filtered_terms:
                    return []
                
                min_required_terms = max(1, int(len(filtered_terms) * min_match_ratio))
                
                from whoosh.qparser import OrGroup
                query_parser = MultifieldParser(
                    searchable_fields,
                    self.index.schema,
                    group=OrGroup,
                    fieldboosts=field_weights
                )
                
                parsed_query = query_parser.parse(" ".join(filtered_terms))
                all_candidates = searcher.search(parsed_query, limit=top_k * 3)
                
                filtered_results = []
                for hit in all_candidates:
                    doc_text = (
                        f"{hit.get('question', '')} "
                        f"{hit.get('standard_answer', '')} "
                        f"{hit.get('raw_content', '')} "
                        f"{hit.get('header', '')} "
                        f"{hit.get('file_source', '')}"
                    ).lower()
                    
                    matched_terms = [term for term in filtered_terms if term.lower() in doc_text]
                    match_count = len(matched_terms)
                    
                    if match_count >= min_required_terms:
                        match_ratio = match_count / len(filtered_terms)
                        match_bonus = 0.4 + 0.6 * match_ratio
                        core_bonus = self._calculate_core_keyword_bonus(hit, filtered_terms)
                        total_bonus = match_bonus * core_bonus
                        
                        hit.score = hit.score * total_bonus
                        
                        filtered_results.append({
                            'hit': hit,
                            'match_count': match_count,
                            'match_ratio': match_ratio,
                            'matched_terms': matched_terms,
                            'core_bonus': core_bonus
                        })
                
                filtered_results.sort(key=lambda x: x['hit'].score, reverse=True)
                final_results = [item['hit'] for item in filtered_results[:top_k]]
                
                return self._format_content_results(final_results, searchable_fields, filtered_results[:len(final_results)])
                
        except Exception as e:
            print(f"❌ 内容字段检索失败: {e}")
            return []

    def _calculate_core_keyword_bonus(self, hit, query_terms):
        """核心关键词加分（原有逻辑）"""
        core_bonus = 1.0
        core_keywords = ['重卡', '轻卡', '国六', '鹰途']
        
        for field in ['header', 'file_source', 'question']:
            field_content = hit.get(field, '').lower()
            
            for term in query_terms:
                if (term in core_keywords or 
                    any(core_word in term for core_word in core_keywords) or
                    self._is_important_term(term)):
                    
                    if term in field_content:
                        if field == 'header':
                            core_bonus *= 1.3
                        elif field == 'file_source':
                            core_bonus *= 1.3
                        elif field == 'question':
                            core_bonus *= 1.1
        
        industry_keywords = ['重卡', '卡车', '货车', '商用车', '柴油车', '载重', '发动机', '零部件', '保用']
        for keyword in industry_keywords:
            doc_text = f"{hit.get('header', '')} {hit.get('file_source', '')} {hit.get('question', '')}".lower()
            if keyword in doc_text:
                core_bonus *= 1.05
                break
        
        return min(core_bonus, 2.0)

    def _is_important_term(self, term):
        """判断重要词汇（原有逻辑）"""
        important_terms = {
            'J6', 'J7', 'J6P', 'J7P', 'JH6', 'JV6',
            '重卡', '轻卡', '中卡'
        }
        return term in important_terms

    def _format_source_header_results(self, results, field_weights, match_info=None):
        """格式化源文件和标题搜索结果（原有逻辑）"""
        formatted_results = []
        
        for i, hit in enumerate(results):
            match_data = match_info[i] if match_info and i < len(match_info) else {}
            
            total_weight = sum(field_weights.values())
            score_breakdown = {}
            
            for field, weight in field_weights.items():
                if hit.get(field):
                    score_breakdown[f'{field}_score'] = hit.score * (weight / total_weight)
                else:
                    score_breakdown[f'{field}_score'] = 0
            
            score_breakdown['total_score'] = hit.score
            score_breakdown['match_count'] = match_data.get('match_count', 0)
            score_breakdown['match_ratio'] = match_data.get('match_ratio', 0)
            
            formatted_results.append({
                'doc_id': hit['doc_id'],
                'question': hit['question'],
                'standard_answer': hit['standard_answer'],
                'raw_content': hit['raw_content'],
                'header': hit['header'],
                'file_source': hit['file_source'],
                'image_url': hit['image_url'],
                'score': hit.score,
                'score_breakdown': score_breakdown,
                'retrieval_type': 'keyword',
                'search_fields': list(field_weights.keys()),
                'matched_terms': match_data.get('matched_terms', [])
            })

        return formatted_results

    def _format_content_results(self, results, search_fields, match_info=None):
        """格式化内容字段搜索结果（原有逻辑）"""
        formatted_results = []
        
        for i, hit in enumerate(results):
            match_data = match_info[i] if match_info and i < len(match_info) else {}
            
            formatted_results.append({
                'doc_id': hit['doc_id'],
                'question': hit['question'],
                'standard_answer': hit['standard_answer'],
                'raw_content': hit['raw_content'],
                'header': hit['header'],
                'file_source': hit['file_source'],
                'image_url': hit['image_url'],
                'score': hit.score,
                'retrieval_type': 'keyword',
                'search_fields': search_fields,
                'matched_terms': match_data.get('matched_terms', []),
                'match_count': match_data.get('match_count', 0),
                'match_ratio': match_data.get('match_ratio', 0)
            })

        return formatted_results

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