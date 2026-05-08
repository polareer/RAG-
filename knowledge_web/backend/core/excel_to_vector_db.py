# -*- coding=utf-8 -*-

import os

import chromadb
from sentence_transformers import SentenceTransformer

os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"


class ExcelToVectorDB:
    def __init__(
        self,
        model_name="BAAI/bge-small-zh",
        db_path="../../knowledge_rag/vector_db",
        collection_name="qa_DL_EMS_J7",
    ):
        print(f"正在加载模型: {model_name}")
        self.model = SentenceTransformer(model_name)
        self.db_path = db_path
        self.collection_name = collection_name
        self.client = chromadb.PersistentClient(path=db_path)

        # 优先打开已有 collection；直接 get_or_create 在当前环境下会触发
        # 一个查询时可复现的兼容问题。
        try:
            self.collection = self.client.get_collection(name=collection_name)
        except Exception:
            self.collection = self.client.get_or_create_collection(name=collection_name)

        print(f"✓ 向量数据库初始化完成! 使用集合: {collection_name}")

    def search_similar_questions(self, question, filter_label, top_k=5, min_score=0.5):
        try:
            query_vector = self.model.encode(
                [question], normalize_embeddings=True
            ).tolist()[0]

            where_filter = None
            if filter_label:
                where_filter = {"label": filter_label}
                print(f"🔍 向量检索过滤条件: label='{filter_label}'")

            results = self.collection.query(
                query_embeddings=[query_vector],
                n_results=top_k,
                where=where_filter,
                include=["metadatas", "documents", "distances"],
            )

            formatted_results = []
            if results["documents"] and results["documents"][0]:
                for i in range(len(results["documents"][0])):
                    distance_value = results["distances"][0][i]
                    score = 1 - distance_value

                    if score >= min_score:
                        metadata = results["metadatas"][0][i]
                        formatted_results.append(
                            {
                                "question": results["documents"][0][i],
                                "chunk_id": metadata.get("chunk_id", ""),
                                "header": metadata.get("header", ""),
                                "raw_content": metadata.get("raw_content", ""),
                                "standard_answer": metadata.get("standard_answer", ""),
                                "image_url": metadata.get("image_url", ""),
                                "file_source": metadata.get("file_source", ""),
                                "label": metadata.get("label", ""),
                                "score": float(score),
                            }
                        )

            print(f"✅ 向量搜索完成: 找到 {len(formatted_results)} 个结果")
            return formatted_results

        except Exception as e:
            print(f"❌ 向量搜索失败: {e}")
            import traceback

            traceback.print_exc()
            return []

    def search_with_filter(self, query: str, top_k: int = 5, min_score: float = 0.3, where_filter: dict = None):
        try:
            query_embedding = self.model.encode(query).tolist()

            query_params = {
                "query_embeddings": [query_embedding],
                "n_results": top_k,
                "include": ["metadatas", "documents", "distances", "embeddings"],
            }

            if where_filter:
                query_params["where"] = where_filter

            results = self.collection.query(**query_params)

            processed_results = []
            if results and results["documents"]:
                for i in range(len(results["documents"][0])):
                    doc_id = results["ids"][0][i] if results["ids"] else f"doc_{i}"
                    document = results["documents"][0][i]
                    distance = results["distances"][0][i]
                    metadata = results["metadatas"][0][i] if results["metadatas"] else {}
                    score = 1.0 / (1.0 + distance) if distance > 0 else 1.0

                    if score >= min_score:
                        processed_results.append(
                            {
                                "id": doc_id,
                                "question": metadata.get("question", ""),
                                "standard_answer": metadata.get("standard_answer", ""),
                                "raw_content": document,
                                "score": score,
                                "distance": distance,
                                "metadata": metadata,
                                "label": metadata.get("label", ""),
                            }
                        )

            processed_results.sort(key=lambda x: x["score"], reverse=True)
            return processed_results[:top_k]

        except Exception as e:
            print(f"向量搜索失败: {e}")
            return []
