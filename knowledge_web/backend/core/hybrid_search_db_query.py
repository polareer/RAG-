# -*- coding=utf-8 -*-
# @Time: 2025/10/23 15:31
# @Author: 邱楠
# @File: hybrid_search_db_query.py
# @Software: PyCharm

import os
import json
import hashlib
from typing import List, Dict, Tuple, Any

from .excel_to_vector_db import ExcelToVectorDB
from .spark_semantic_analyzer import SparkSemanticAnalyzer
from .whoosh_retriever_v2 import WhooshRetriever
from .reranker import Reranker, DummyReranker
from .final_answer_generate import DoubaoAnswerGenerator

os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'
CORE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CORE_DIR, "..", "..", ".."))


class HybridSearchDBQuery:
    """混合检索系统"""
    def __init__(self,
                 db_path: str = "../../knowledge_rag/vector_db",
                 whoosh_index_dir: str = "../../knowledge_rag/whoosh_index",
                 model_name: str = 'BAAI/bge-small-zh',
                 reranker_model: str = "BAAI/bge-reranker-base",
                 collection_name: str = None,
                 use_semantic_analysis: bool = True,
                 use_reranker: bool = True,
                 spark_appid: str = None,
                 spark_apikey: str = None,
                 spark_apisecret: str = None,
                 doubao_api_key: str = "4c106983-6562-442f-bee2-f2215a43c9cb",
                 base_url: str = "https://ark.cn-beijing.volces.com/api/v3",
                 doubao_model_id: str = "ep-20260304103628-zhvh4"):

        print("🚀 初始化混合检索系统...")

        # 保存初始化参数
        self.db_path = self._resolve_project_path(db_path)
        self.model_name = model_name
        self.default_collection_name = collection_name or "qa_DL_EMS_J7"  # 添加默认值
        self.whoosh_base_index_dir = self._resolve_project_path(whoosh_index_dir)

        # 初始化向量检索
        self.vector_db = ExcelToVectorDB(
            model_name=model_name,
            db_path=self.db_path,
            collection_name=self.default_collection_name
        )

        # 添加初始化选项
        self.auto_init_indices = True  # 是否自动检查并初始化索引
        
        # 在初始化时自动检查索引状态（数据更新时，删除原有索引，创建新的索引）
        # if self.auto_init_indices:
        #     self._auto_check_and_init_indices()

        # 初始化关键词检索
        current_index_dir = os.path.join(self.whoosh_base_index_dir, self.default_collection_name)
        os.makedirs(current_index_dir, exist_ok=True)  # 确保目录存在
        
        self.keyword_retriever = WhooshRetriever(current_index_dir)

        # 初始化语义分析
        self.use_semantic_analysis = use_semantic_analysis
        self.semantic_analyzer = None
        if use_semantic_analysis and spark_appid and spark_apikey and spark_apisecret:
            try:
                self.semantic_analyzer = SparkSemanticAnalyzer(
                    APPID=spark_appid,
                    APIKey=spark_apikey,
                    APISecret=spark_apisecret
                )
                print("✓ 语义分析器初始化完成!")
            except Exception as e:
                print(f"❌ 语义分析器初始化失败: {e}")
                self.use_semantic_analysis = False
        
        #  初始化答案生成器
        try:
            self.answer_generator = DoubaoAnswerGenerator(
                api_key=doubao_api_key,
                base_url=base_url,
                model_id=doubao_model_id
            )
            print("✓ 答案生成器初始化完成!")
        except Exception as e:
            print(f"❌ 答案生成器初始化失败: {e}")
            self.use_semantic_analysis = False

        # 初始化重排序器
        self.use_reranker = use_reranker
        self.reranker = None
        if use_reranker:
            try:
                self.reranker = Reranker(reranker_model)
            except Exception as e:
                print(f"❌ 重排序器初始化失败: {e}")
                print("⚠️  将使用虚拟重排序器")
                self.reranker = DummyReranker()
                self.use_reranker = False
        else:
            print("正在使用虚拟重排序器")
            self.reranker = DummyReranker()

        print("✓ 混合检索系统初始化完成!")
        print(f"🔧 语义分析: {'已启用' if self.use_semantic_analysis else '已禁用'}")
        print(f"🔧 重排序: {'已启用' if self.use_reranker else '已禁用'}")

    def _resolve_project_path(self, path: str) -> str:
        """Resolve storage paths to project-root-relative paths on Windows."""
        if os.path.isabs(path):
            absolute_path = path
        else:
            normalized = path.replace("\\", "/")
            if "knowledge_rag/" in normalized:
                suffix = normalized.split("knowledge_rag/", 1)[1].replace("/", os.sep)
                absolute_path = os.path.join(PROJECT_ROOT, "knowledge_rag", suffix)
            elif "knowledge_web/" in normalized:
                suffix = normalized.split("knowledge_web/", 1)[1].replace("/", os.sep)
                absolute_path = os.path.join(PROJECT_ROOT, "knowledge_web", suffix)
            else:
                absolute_path = os.path.abspath(os.path.join(PROJECT_ROOT, normalized))

        # ChromaDB queries are stable here with project-relative paths, but can
        # fail under absolute Windows paths containing non-ASCII characters.
        return os.path.relpath(absolute_path, os.getcwd())

    def _determine_collection_name(self, engine_model: str = None, vehicle_series: str = None) -> str:
        """
        根据发动机型号和车系确定使用的collection名称
        
        Args:
            engine_model: 发动机型号
            vehicle_series: 车系
            
        Returns:
            str: collection名称
        """
        if not engine_model:
            return self.default_collection_name
            
        engine_model = engine_model.strip()
        vehicle_series = vehicle_series.strip() if vehicle_series else ""
        
        collection_map = {
            "解放自主国六发动机": {
                "鹰途": "qa_DL_EMS_YT",
                "J7": "qa_DL_EMS_J7",
                "J7H": "qa_DL_EMS_J7"
            },
            "锡柴Econtrol": {
                "default": "qa_Econtrol"
            },
            "康明斯柴油": {
                "default": "qa_KANGMINGSI_CHAIYOU"
            },
            "康明斯天然气": {
                "default": "qa_KANGMINGSI_QI"
            },
            "潍柴天然气OH6": {
                "default": "qa_OH6"
            }
        }
        
        # 查找对应的collection
        if engine_model in collection_map:
            engine_config = collection_map[engine_model]
            
            # 对于解放自主国六发动机，需要根据车系判断
            if engine_model == "解放自主国六发动机" and vehicle_series:
                for series_key, collection_name in engine_config.items():
                    if vehicle_series == series_key:
                        print(f"📌 使用collection: {collection_name} (发动机: {engine_model}, 车系: {vehicle_series})")
                        return collection_name
            
            # 对于其他发动机型号，或者车系不匹配的情况，使用默认
            default_collection = engine_config.get("default")
            if default_collection:
                print(f"📌 使用collection: {default_collection} (发动机: {engine_model})")
                return default_collection
        
        # 如果没有找到匹配的，使用默认collection
        print(f"⚠️ 未找到匹配的collection配置，使用默认: {self.default_collection_name}")
        return self.default_collection_name

    def _auto_check_and_init_indices(self):
            """自动检查并初始化缺失的索引"""
            print("🔍 自动检查Collection索引状态...")
            
            required_collections = [
                "qa_DL_EMS_J7",
                "qa_DL_EMS_YT", 
                "qa_Econtrol",
                "qa_KANGMINGSI_CHAIYOU",
                "qa_KANGMINGSI_QI",
                "qa_OH6"
            ]
            
            missing_indices = []
            
            for collection_name in required_collections:
                index_dir = os.path.join(self.whoosh_base_index_dir, collection_name)
                
                # 检查索引是否存在
                if not os.path.exists(index_dir) or not os.listdir(index_dir):
                    missing_indices.append(collection_name)
                    print(f"   ❌ {collection_name}: 索引缺失")
                else:
                    print(f"   ✅ {collection_name}: 索引已存在")
            
            # 如果有缺失的索引，询问是否自动构建
            if missing_indices and len(missing_indices) > 0:
                print(f"\n⚠️  发现 {len(missing_indices)} 个缺失的索引:")
                for name in missing_indices:
                    print(f"   - {name}")
                
                # 自动构建或提示用户
                response = input("是否自动构建缺失的索引? (y/n): ").strip().lower()
                if response == 'y':
                    self.build_all_collection_indices()
                else:
                    print("跳过索引构建，系统可能无法正常工作。")

    def build_all_collection_indices(self):
        """为所有Collection构建Whoosh索引"""
        print("📚 开始为所有Collection构建Whoosh索引...")
        
        collection_names = [
            "qa_DL_EMS_J7",
            "qa_DL_EMS_YT", 
            "qa_Econtrol",
            "qa_KANGMINGSI_CHAIYOU",
            "qa_KANGMINGSI_QI",
            "qa_OH6"
        ]
        
        for collection_name in collection_names:
            print(f"\n🔨 处理Collection: {collection_name}")
            
            try:
                # 1. 创建向量数据库连接
                vector_db = ExcelToVectorDB(
                    model_name=self.model_name,
                    db_path=self.db_path,
                    collection_name=collection_name
                )
                
                # 2. 获取文档数据
                documents = self._get_documents_from_specific_collection(vector_db)
                print(f"📊 获取到 {len(documents)} 个文档")
                
                if documents:
                    # 3. 构建对应的Whoosh索引目录
                    index_dir = os.path.join(self.whoosh_base_index_dir, collection_name)
                    os.makedirs(index_dir, exist_ok=True)
                    
                    # 4. 创建检索器并构建索引
                    retriever = WhooshRetriever(index_dir)
                    retriever.build_index(documents, overwrite=True)
                    
                    # 5. 验证索引
                    if retriever.load_index():
                        info = retriever.get_index_info()
                        print(f"✅ 索引构建成功: {info}")
                    else:
                        print(f"❌ 索引加载失败")
                else:
                    print(f"⚠️  Collection为空，跳过索引构建")
                    
            except Exception as e:
                print(f"❌ 处理Collection {collection_name} 失败: {e}")
        
        print("\n🎉 所有Collection索引构建完成!")

    def _get_documents_from_specific_collection(self, vector_db) -> List[Dict]:
        """从指定的向量数据库获取文档数据"""
        try:
            # 从向量数据库获取所有数据
            all_data = vector_db.collection.get()
            
            print(f"📊 向量数据库中总文档数: {len(all_data['ids'])}")
            
            documents = []
            
            for i in range(len(all_data['ids'])):
                # 处理文档ID
                doc_id = all_data['ids'][i]
                if isinstance(doc_id, list) and doc_id:
                    doc_id = doc_id[0]
                
                # 处理文档内容
                doc_content = all_data['documents'][i]
                if isinstance(doc_content, list) and doc_content:
                    doc_content = doc_content[0]
                
                # 处理metadata
                metadata = all_data['metadatas'][i]
                if isinstance(metadata, list) and metadata:
                    metadata = metadata[0]
                
                # 构建文档
                document = {
                    'doc_id': doc_id,
                    'question': doc_content,
                    'standard_answer': metadata.get('standard_answer', '') if metadata else '',
                    'raw_content': metadata.get('raw_content', '') if metadata else '',
                    'header': metadata.get('header', '') if metadata else '',
                    'file_source': metadata.get('file_source', '') if metadata else '',
                    'image_url': metadata.get('image_url', '') if metadata else '',
                    'label': metadata.get('label', '') if metadata else ''
                }
                
                documents.append(document)
            
            return documents
            
        except Exception as e:
            print(f"❌ 从向量数据库获取数据失败: {e}")
            return []

    def set_collection_by_engine(self, engine_model: str = None, vehicle_series: str = None):
        """
        根据发动机型号和车系设置对应的collection
        """
        collection_name = self._determine_collection_name(engine_model, vehicle_series)
        
        # 如果collection名称与当前不同，重新初始化vector_db
        if collection_name != self.vector_db.collection_name:
            print(f"🔄 切换到collection: {collection_name}")
            try:
                # 1. 重新创建向量数据库连接
                self.vector_db = ExcelToVectorDB(
                    model_name=self.model_name,
                    db_path=self.db_path,
                    collection_name=collection_name
                )
                print(f"✅ 向量collection切换成功: {collection_name}")
                
                # 2. 重新创建关键词检索器 - 关键：使用对应的索引目录
                # 构建对应collection的Whoosh索引目录
                current_index_dir = os.path.join(self.whoosh_base_index_dir, collection_name)
                os.makedirs(current_index_dir, exist_ok=True)  # 确保目录存在
                
                # 创建新的Whoosh检索器
                self.keyword_retriever = WhooshRetriever(current_index_dir)
                print(f"✅ 关键词检索器切换成功，索引目录: {current_index_dir}")
                
                # 3. 检查索引是否存在，如果不存在则自动构建
                if not self._ensure_keyword_index_exists():
                    print(f"⚠️  索引不存在，自动构建中...")
                    # 从当前向量collection获取数据构建索引
                    documents = self._get_documents_from_vector_db()
                    if documents:
                        self.keyword_retriever.build_index(documents, overwrite=True)
                        print(f"✅ 自动构建索引完成，共索引 {len(documents)} 个文档")
                    else:
                        print(f"⚠️  无法获取文档数据，索引为空")
                
            except Exception as e:
                print(f"❌ collection切换失败: {e}")
                # 出错时使用默认collection
                self.vector_db = ExcelToVectorDB(
                    model_name=self.model_name,
                    db_path=self.db_path,
                    collection_name=self.default_collection_name
                )
                # 同时恢复默认的Whoosh检索器
                default_index_dir = os.path.join(self.whoosh_base_index_dir, self.default_collection_name)
                self.keyword_retriever = WhooshRetriever(default_index_dir)
                    
        else:
            print(f"✅ 已在使用正确的collection: {collection_name}")

    def build_keyword_index(self, documents: List[Dict]):
        """构建关键词检索索引"""
        print("📚 构建关键词检索索引...")
        self.keyword_retriever.build_index(documents, overwrite=True)

    def optimize_question_with_semantic(self, question: str) -> str:
        """语义优化：开关关闭或组件失效时原样返回"""
        if not self.use_semantic_analysis or not self.semantic_analyzer:
            return question
        try:
            return self.semantic_analyzer.optimize_question(question)
        except Exception as e:
            print(f"❌ 语义分析出错: {e}")
            return question

    def hybrid_search(self,
                      question: str,
                      top_k_vec: int = 20,
                      top_k_kw: int = 20,
                      top_k_final: int = 5,
                      min_score: float = 0.3,
                      use_semantic: bool = None,
                      fusion_method: str = "rerank",
                      engine_model: str = None,
                      vehicle_series: str = None,
                      filter_label: str = None) -> List[Dict]:
        """
        混合检索

        Args:
            question: 查询问题
            top_k_vec: 向量检索召回数量
            top_k_kw: 关键词检索召回数量
            top_k_final: 最终返回数量
            min_score: 最小相似度阈值
            use_semantic: 是否使用语义分析
            fusion_method: 融合方法 (rerank/reciprocal_rank/score_fusion)
            engine_model: 发动机型号
            vehicle_series: 车系
            filter_label: 过滤标签
        """
        # 根据发动机型号设置collection
        self.set_collection_by_engine(engine_model, vehicle_series)

        # 1. 如果前端没给值，再用实例级默认
        if use_semantic is None:
            use_semantic = self.use_semantic_analysis

        original_question = question

        # 2. 只有显式打开时才走 Spark 语义优化
        print(f"🔍 原始问题: '{question}'")
        if use_semantic:
            question = self.optimize_question_with_semantic(question)
            if question != original_question:
                print(f"🎯 优化后问题: {question}")
        else:
            print("⚙️  使用原始问题（语义优化已关闭）")

        if engine_model:
            engine_model = engine_model.upper().replace(" ", "")
            print(f"🚗 发动机型号: {engine_model}")
        if vehicle_series:
            vehicle_series = vehicle_series.upper().replace(" ", "")
            print(f"🚙 车系: {vehicle_series}")
        if filter_label:
            filter_label = filter_label.strip()
            print(f"🏷️ 过滤标签: {filter_label}")
        print(f"📊 检索参数: vec_k={top_k_vec}, kw_k={top_k_kw}, final_k={top_k_final}")
        print("-" * 80)

        # 并行执行两种检索
        vector_results = self._vector_retrieval(question, top_k_vec, min_score, filter_label)
        keyword_results = self._keyword_retrieval(question, top_k_kw, filter_label)

        print(f"📈 检索结果: 向量={len(vector_results)}条, 关键词={len(keyword_results)}条")

        # 结果融合
        if fusion_method == "rerank":
            final_results = self._fusion_by_rerank(question, vector_results, keyword_results, top_k_final)
        elif fusion_method == "reciprocal_rank":
            final_results = self._fusion_by_reciprocal_rank(vector_results, keyword_results, top_k_final)
        elif fusion_method == "score_fusion":
            final_results = self._fusion_by_score(vector_results, keyword_results, top_k_final)
        else:
            final_results = self._fusion_by_rerank(question, vector_results, keyword_results, top_k_final)
        
        # 生成最终答案
        if final_results:
            try:
                # 获取所有的原文
                # for item in final_results:
                #     print(f"   内容原文: {item.get('raw_content', '')[:100]}...")
                qa_content = [item.get('raw_content', '') for item in final_results]
                # 生成综合答案
                generated_answer = self.answer_generator.generate_final_answer(question, qa_content)
                final_results.append({'generated_summary_answer': generated_answer})
                # print(f"✅ 最终答案生成完成: {generated_answer}")
            except Exception as e:
                print(f"❌ 生成答案失败: {e}")
                generated_answer = "答案生成失败，请稍后重试。"
                final_results.append({'generated_summary_answer': generated_answer})
        return final_results

    def _filter_by_engine_model(self, engine_model: str) -> set:
        """
        根据发动机型号筛选文档，返回符合条件的文档ID集合
        """
        try:
            filtered_doc_ids = set()

            # 从向量数据库中获取所有数据并筛选
            all_data = self.vector_db.collection.get()
            
            print(f"🔍 发动机型号筛选: 数据库中共有 {len(all_data.get('ids', []))} 个文档")
            
            for i, metadata in enumerate(all_data['metadatas']):
                header = metadata.get('header', '')
                raw_content = metadata.get('raw_content', '')
                file_engine_model = metadata.get('engine_model', '')
                
                # 使用发动机型号进行筛选
                # if file_engine_model == engine_model:
                if True:
                    # 生成与Whoosh检索一致的doc_id
                    content = f"{all_data['documents'][i]}|{metadata.get('standard_answer', '')}|{raw_content}"
                    content_hash = hashlib.md5(content.encode('utf-8')).hexdigest()
                    doc_id = f"doc_{content_hash}"
                    filtered_doc_ids.add(doc_id)
            
            print(f"✅ 车系筛选完成: 找到 {len(filtered_doc_ids)} 个匹配文档")
            return filtered_doc_ids
            
        except Exception as e:
            print(f"❌ 车系筛选失败: {e}")
            import traceback
            print(f"🔍 详细错误信息: {traceback.format_exc()}")
            return set()
    
    def _vector_retrieval(self, question: str, top_k: int, min_score: float, filter_label: str) -> List[Dict]:
        """向量检索 - 在筛选后的文档子集中检索"""
        try:
            print(f"🔍 向量检索开始: question='{question}', label='{filter_label}', top_k={top_k}, min_score={min_score}")
            
            filtered_results = self.vector_db.search_similar_questions(
                question=question,
                filter_label=filter_label,
                top_k=top_k * 3,
                min_score=min_score
            )
            
            print(f"✅ 向量检索完成，筛选后 {len(filtered_results)} 个结果")
            return filtered_results
            
        except Exception as e:
            print(f"❌ 向量检索失败: {e}")
            import traceback
            print(f"🔍 详细错误信息: {traceback.format_exc()}")
            return []

    def _keyword_retrieval(self, question: str, top_k: int, filter_label: str = None) -> List[Dict]:
        """关键词检索 - 使用 WhooshRetriever 的现有方法"""
        try:
            if not self._ensure_keyword_index_exists():
                print("⚠️ 关键词索引不可用，返回空结果")
                return []
            
            filtered_results = self.keyword_retriever.search_keywords(question, filter_label, top_k * 3)
            
            print(f"✅ 关键词检索完成，筛选后 {len(filtered_results)} 个结果")
            return filtered_results[:top_k]  # 确保不超过top_k
                    
        except Exception as e:
            print(f"❌ 关键词检索失败: {e}")
            import traceback
            print(f"🔍 详细错误信息: {traceback.format_exc()}")
            return []

    def _ensure_keyword_index_exists(self) -> bool:
        """确保关键词索引存在 - 增强版本"""
        # 先尝试加载现有索引
        if self.keyword_retriever.load_index():
            # 验证索引是否有效
            try:
                info = self.keyword_retriever.get_index_info()
                # print(f"✓ 关键词索引已加载: {info}")
                return True
            except Exception as e:
                print(f"⚠️ 索引加载但可能损坏: {e}")
        
        print("📚 关键词索引不存在或损坏，尝试自动构建...")
        return self._build_keyword_index_from_vector_db()

    def _build_keyword_index_from_vector_db(self) -> bool:
        """从向量数据库构建关键词索引"""
        try:
            documents = self._get_documents_from_vector_db()
            if documents:
                print(f"🔄 获取到 {len(documents)} 个文档，构建关键词索引...")
                self.keyword_retriever.build_index(documents)
                
                # 验证构建结果
                if self.keyword_retriever.load_index():
                    info = self.keyword_retriever.get_index_info()
                    print(f"✓ 关键词索引构建成功: {info}")
                    return True
            
            print("⚠️  无法构建关键词索引")
            return False
        except Exception as e:
            print(f"❌ 自动构建关键词索引失败: {e}")
            return False

    def _get_documents_from_vector_db(self) -> List[Dict]:
        """直接从向量数据库获取文档数据（不通过JSON文件）"""
        try:
            print("🔄 直接从向量数据库获取文档数据...")
            
            # 直接从向量数据库获取所有数据
            all_data = self.vector_db.collection.get()
            
            print(f"📊 向量数据库中总文档数: {len(all_data['ids'])}")
            
            documents = []
            labels_found = set()
            
            for i in range(len(all_data['ids'])):
                # 处理文档ID
                doc_id = all_data['ids'][i]
                if isinstance(doc_id, list) and doc_id:
                    doc_id = doc_id[0]
                
                # 处理文档内容
                doc_content = all_data['documents'][i]
                if isinstance(doc_content, list) and doc_content:
                    doc_content = doc_content[0]
                
                # 处理metadata
                metadata = all_data['metadatas'][i]
                if isinstance(metadata, list) and metadata:
                    metadata = metadata[0]
                
                # ✅ 直接从metadata获取label
                label = metadata.get('label', '') if metadata else ''
                
                # 收集找到的label
                if label:
                    labels_found.add(label)
                
                # 构建文档
                document = {
                    'doc_id': doc_id,
                    'question': doc_content,  # 问题内容
                    'standard_answer': metadata.get('standard_answer', '') if metadata else '',
                    'raw_content': metadata.get('raw_content', '') if metadata else '',
                    'header': metadata.get('header', '') if metadata else '',
                    'file_source': metadata.get('file_source', '') if metadata else '',
                    'image_url': metadata.get('image_url', '') if metadata else '',
                    'label': label  # ✅ 关键：直接从metadata获取
                }
                
                # 打印前5个文档的调试信息
                if i < 5:
                    print(f"📝 文档{i+1}:")
                    print(f"  ID: {doc_id}")
                    print(f"  Label: '{label}'")
                    print(f"  问题: {doc_content[:50]}...")
                    if metadata:
                        print(f"  Metadata keys: {list(metadata.keys())}")
                
                documents.append(document)
            
            print(f"\n📊 数据统计:")
            print(f"  总文档数: {len(documents)}")
            print(f"  找到的label数量: {len(labels_found)}")
            print(f"  label值: {list(labels_found)[:10]}")  # 显示前10个
            
            return documents
            
        except Exception as e:
            print(f"❌ 从向量数据库获取数据失败: {e}")
            import traceback
            traceback.print_exc()
            return []

    def _fusion_by_rerank(self, question: str, vector_results: List[Dict],
                          keyword_results: List[Dict], top_k: int) -> List[Dict]:
        """通过重排序进行结果融合"""
        # 合并结果并去重
        all_results = self._merge_and_deduplicate(vector_results, keyword_results)
        print(f"🔄 融合前总结果数: {len(all_results)}")

        if not all_results:
            return []

        # 重排序
        reranked_results = self.reranker.rerank_batch(question, all_results, top_k)

        # 格式化最终结果
        final_results = []
        for i, result in enumerate(reranked_results):
            # 确保 raw_content 是字符串，防止前端对其调用字符串方法时报错
            if 'raw_content' in result and not isinstance(result['raw_content'], str):
                try:
                    result['raw_content'] = json.dumps(result['raw_content'], ensure_ascii=False)
                except Exception:
                    result['raw_content'] = str(result['raw_content'])

            # 统一 _rerank 字段结构（兼容 reranker 返回 rerank_score 或 final_score 的实现差异）
            if 'rerank_score' in result and '_rerank' not in result:
                try:
                    result['_rerank'] = {'score': float(result.get('rerank_score', result.get('final_score', 0)))}
                except Exception:
                    result['_rerank'] = {'score': result.get('rerank_score', result.get('final_score', 0))}

            result['final_rank'] = i + 1
            result['final_score'] = result.get('_rerank', {}).get('score', result.get('score', 0))
            final_results.append(result)

        return final_results

    def _fusion_by_reciprocal_rank(self, vector_results: List[Dict],
                                   keyword_results: List[Dict], top_k: int) -> List[Dict]:
        """通过倒数排名融合（RRF）"""
        # 构建文档到排名的映射
        vector_ranks = {result['doc_id']: rank for rank, result in enumerate(vector_results, 1)}
        keyword_ranks = {result['doc_id']: rank for rank, result in enumerate(keyword_results, 1)}

        # 合并所有文档ID
        all_doc_ids = set(vector_ranks.keys()) | set(keyword_ranks.keys())

        # 计算RRF分数
        rrf_scores = []
        for doc_id in all_doc_ids:
            vector_rank = vector_ranks.get(doc_id, len(vector_results) + 1)
            keyword_rank = keyword_ranks.get(doc_id, len(keyword_results) + 1)

            rrf_score = (1 / (60 + vector_rank)) + (1 / (60 + keyword_rank))
            rrf_scores.append((doc_id, rrf_score))

        # 按RRF分数排序
        rrf_scores.sort(key=lambda x: x[1], reverse=True)

        # 构建最终结果
        final_results = []
        all_results_dict = {result['doc_id']: result for result in vector_results + keyword_results}

        for i, (doc_id, score) in enumerate(rrf_scores[:top_k]):
            result = all_results_dict[doc_id].copy()
            result['final_rank'] = i + 1
            result['final_score'] = score
            result['fusion_method'] = 'reciprocal_rank'
            final_results.append(result)

        return final_results

    def _fusion_by_score(self, vector_results: List[Dict],
                         keyword_results: List[Dict], top_k: int) -> List[Dict]:
        """通过分数融合 - 修正：添加归一化处理"""
        # 合并结果并去重
        all_results = self._merge_and_deduplicate(vector_results, keyword_results)

        if not all_results:
            return []

        # 归一化分数并融合 - 修正：添加归一化处理
        vector_scores = [r['vector_score'] for r in all_results if r['retrieval_type'] == 'vector'] or [1.0]
        keyword_scores = [r['score'] for r in all_results if r['retrieval_type'] == 'keyword'] or [1.0]

        max_vector_score = max(vector_scores)
        max_keyword_score = max(keyword_scores)

        for result in all_results:
            if result['retrieval_type'] == 'vector':
                # 向量分数归一化
                normalized_vector = result['vector_score'] / max_vector_score if max_vector_score > 0 else 0
                result['final_score'] = 0.6 * normalized_vector
            else:
                # 关键词分数归一化
                normalized_keyword = result['score'] / max_keyword_score if max_keyword_score > 0 else 0
                result['final_score'] = 0.4 * normalized_keyword

        # 按融合分数排序
        all_results.sort(key=lambda x: x['final_score'], reverse=True)

        # 添加最终排名
        for i, result in enumerate(all_results[:top_k]):
            result['final_rank'] = i + 1
            result['fusion_method'] = 'score_fusion'

        return all_results[:top_k]

    def _merge_and_deduplicate(self, vector_results: List[Dict], keyword_results: List[Dict]) -> List[Dict]:
        """合并结果并去重 - 基于raw_content内容（带调试信息）"""
        seen_raw_contents = set()
        merged_results = []
        duplicate_count = 0
        
        # 首先添加所有向量结果
        for vec_result in vector_results:
            raw_content = vec_result.get('raw_content', '').strip()
            
            if not raw_content:
                # 如果没有raw_content，直接添加
                vec_result['_is_duplicate'] = False
                merged_results.append(vec_result)
            elif raw_content not in seen_raw_contents:
                seen_raw_contents.add(raw_content)
                vec_result['_is_duplicate'] = False
                merged_results.append(vec_result)
            else:
                vec_result['_is_duplicate'] = True
                duplicate_count += 1
                # print(f"🔍 跳过重复向量结果: {vec_result.get('question', '')[:50]}...")
        
        # 然后添加关键词结果
        for kw_result in keyword_results:
            raw_content = kw_result.get('raw_content', '').strip()
            
            if not raw_content:
                # 如果没有raw_content，直接添加
                kw_result['_is_duplicate'] = False
                merged_results.append(kw_result)
            elif raw_content not in seen_raw_contents:
                seen_raw_contents.add(raw_content)
                kw_result['_is_duplicate'] = False
                merged_results.append(kw_result)
            else:
                kw_result['_is_duplicate'] = True
                duplicate_count += 1
                # print(f"🔍 跳过重复关键词结果: {kw_result.get('question', '')[:50]}...")
        
        print(f"🔄 合并统计: 总结果{len(merged_results)}个, 去重{duplicate_count}个")
    
        return merged_results

    def format_hybrid_results(self, results: List[Dict]) -> str:
        """格式化混合检索结果 - 增强版，显示检索阶段信息"""
        if not results:
            return "❌ 未找到相关答案"

        formatted_output = f"✅ 混合检索找到 {len(results)} 个最佳结果:\n\n"

        for i, result in enumerate(results, 1):
            formatted_output += f"【结果 {i}】最终分数: {result.get('final_score', 0):.4f}\n"
            formatted_output += f"📊 检索方式: {result.get('retrieval_type', 'unknown')}"
            
            # 显示关键词检索的详细信息
            if result.get('retrieval_type') == 'keyword':
                if result.get('search_stage'):
                    formatted_output += f" ({result['search_stage']})"
                if result.get('search_fields'):
                    formatted_output += f" [字段: {', '.join(result['search_fields'])}]"
                    
            if '_rerank' in result:
                formatted_output += f" → 重排序"
            formatted_output += "\n"

            formatted_output += f"📝 问题: {result.get('question', '')}\n"
            formatted_output += f"💡 答案: {result.get('standard_answer', '')}\n"
            formatted_output += f"🏷️ 分类: {result.get('header', '')}\n"
            formatted_output += f"📁 来源: {result.get('file_source', '')}\n"

            # 显示分数详情
            if result.get('score_breakdown'):
                breakdown = result['score_breakdown']
                formatted_output += f"🔢 分数分解: 总分={breakdown.get('total_score', 0):.4f}"
                if 'file_source_score' in breakdown:
                    formatted_output += f", 文件源={breakdown['file_source_score']:.4f}"
                if 'header_score' in breakdown:
                    formatted_output += f", 标题={breakdown['header_score']:.4f}"
                formatted_output += "\n"

            raw_content = result.get('raw_content', '')
            if raw_content:
                formatted_output += "📃 原文: \n" + "*" * 60 + "\n" + f"{raw_content}\n" + "*" * 60 + "\n"

            image_url = result.get('image_url', '无')
            formatted_output += f"🔗 图片: {image_url}\n"

            # 显示详细分数信息
            if 'score' in result and 'score_breakdown' not in result:
                formatted_output += f"🔢 原始分数: {result['score']:.4f}\n"
            if 'vector_score' in result:
                formatted_output += f"🔢 向量分数: {result['vector_score']:.4f}\n"
            if '_rerank' in result:
                formatted_output += f"🎯 重排序分数: {result['_rerank']['score']:.4f}\n"

            formatted_output += "-" * 60 + "\n"

        return formatted_output

    def debug_keyword_index(self):
        """调试关键词索引状态"""
        print("\n🔍 调试关键词索引状态...")
        print(f"索引目录: {self.keyword_retriever.index_dir}")
        print(f"索引信息: {self.keyword_retriever.get_index_info()}")
        
        # 调试字段内容
        self.keyword_retriever.debug_field_content("file_source")
        self.keyword_retriever.debug_field_content("header")

    def interactive_hybrid_query(self):
        """交互式混合检索 - 增强版，添加调试选项"""
        print("\n🎯 进入混合检索交互模式")
        print("输入 'quit' 或 'exit' 退出程序")
        print("输入 'debug' 调试索引状态")
        print("=" * 60)

        while True:
            try:
                question = input("\n请输入问题: ").strip()

                if question.lower() in ['quit', 'exit', '退出']:
                    print("👋 再见！")
                    break
                elif question.lower() == 'debug':
                    self.debug_keyword_index()
                    continue

                if not question:
                    print("⚠️  问题不能为空，请重新输入")
                    continue

                # 让用户选择融合方式
                fusion_method = input("选择融合方式 (rerank/rrf/score) [rerank]: ").strip().lower()
                if fusion_method not in ['rerank', 'rrf', 'score']:
                    fusion_method = 'rerank'
                if fusion_method == 'rrf':
                    fusion_method = 'reciprocal_rank'
                elif fusion_method == 'score':
                    fusion_method = 'score_fusion'

                # 执行混合检索
                results = self.hybrid_search(
                    question=question,
                    top_k_vec=20,
                    top_k_kw=20,
                    top_k_final=5,
                    min_score=0.3,
                    fusion_method=fusion_method
                )

                # 显示结果
                print(self.format_hybrid_results(results))

            except KeyboardInterrupt:
                print("\n\n👋 用户中断，再见！")
                break
            except Exception as e:
                print(f"❌ 检索过程中出错: {e}")
