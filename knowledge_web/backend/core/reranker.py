# -*- coding=utf-8 -*-
# @Time: 2025/10/23 14:51
# @Author: 邱楠
# @File: reranker.py
# @Software: PyCharm

import torch
from typing import List, Dict
import numpy as np
from tqdm import tqdm
from concurrent.futures import ThreadPoolExecutor


class Reranker:
    """重排序器基类"""

    def __init__(self, model_name: str = "BAAI/bge-reranker-base"):
        self.model_name = model_name
        self.reranker = None
        self._load_model()

    def _load_model(self):
        """加载重排序模型"""
        try:
            from FlagEmbedding import FlagReranker
            self.reranker = FlagReranker(self.model_name, use_fp16=False)
            print(f"✓ 重排序模型加载成功: {self.model_name}")
        except ImportError:
            print("❌ 请安装FlagEmbedding: pip install FlagEmbedding")
            raise
        except Exception as e:
            print(f"❌ 模型加载失败: {e}")
            raise

    # def compute_score(self, query: str, document: str) -> float:
    #     """计算查询-文档相关性分数"""
    #     try:
    #         with torch.no_grad():
    #             score = self.reranker.compute_score([query, document])
    #             return float(score)
    #     except Exception as e:
    #         print(f"❌ 重排序计算失败: {e}")
    #         return 0.0

    def rerank_batch(self, query: str, documents: List[Dict], top_k: int = 5) -> List[Dict]:
        """批量重排序（优化版本）"""
        if not documents:
            return []

        print(f"🔧 对 {len(documents)} 个候选文档进行重排序...")

        try:
             # 优化1: 并行预处理文档文本
            with ThreadPoolExecutor(max_workers=4) as executor:
                doc_texts = list(executor.map(self._prepare_document_text, documents))
            
            # 优化2: 批量构建查询-文档对
            pairs = [[query, doc_text] for doc_text in doc_texts]
            valid_documents = documents.copy()  # 假设所有文档都有效

            if not pairs:
                print("❌ 没有有效的文档可用于重排序")
                return []

            # 优化3: 使用更大的batch_size
            with tqdm(total=len(pairs), desc="重排序进度") as pbar:
                scores = self.reranker.compute_score(
                    pairs,
                    batch_size=64,  # 增加batch_size
                    normalize=True
                )
                pbar.update(len(pairs))

            # 优化4: 批量更新分数
            for i, (doc, score) in enumerate(zip(valid_documents, scores)):
                doc['rerank_score'] = float(score)
                doc['final_score'] = float(score)

            # 按重排序分数排序
            reranked_results = sorted(
                valid_documents,
                key=lambda x: x.get('rerank_score', 0),
                reverse=True
            )

            print(f"✅ 重排序完成，返回前 {min(top_k, len(reranked_results))} 个结果")
            return reranked_results[:top_k]

        except Exception as e:
            print(f"❌ 批量重排序失败: {e}")
            # 失败时返回原始排序
            for doc in documents:
                doc['rerank_score'] = doc.get('score', 0.3)
            return documents[:top_k]

    def _prepare_document_text(self, doc: Dict) -> str:
        """准备文档文本用于重排序"""
        # 组合问题、答案和原始内容作为文档表示
        parts = []

        # 按重要性顺序组合
        if doc.get('question'):
            parts.append(f"问题: {doc['question']}")
        if doc.get('standard_answer'):
            parts.append(f"答案: {doc['standard_answer']}")
        if doc.get('raw_content'):
            # 限制原始内容长度，避免过长文本
            raw_content = doc['raw_content']
            if len(raw_content) > 1000:
                raw_content = raw_content[:1000] + "..."
            parts.append(f"内容: {raw_content}")

        text = " | ".join(parts)

        # 确保文本不为空
        if not text.strip():
            text = "无内容"

        return text
    
    def rerank_batch_advanced(self, query: str, documents: List[Dict], top_k: int = 5) -> List[Dict]:
        """高级批量重排序（进一步优化）"""
        if len(documents) <= 1:
            return documents

        print(f"🔧 对 {len(documents)} 个候选文档进行重排序...")
        
        try:
            # 预过滤：如果文档数量很大，先进行简单过滤
            if len(documents) > 100:
                documents = self._prefilter_documents(documents, query)
            
            # 批量预处理
            doc_texts = [self._prepare_document_text_optimized(doc) for doc in documents]
            pairs = [[query, doc_text] for doc_text in doc_texts]
            
            # 批量评分
            scores = self.reranker.compute_score(pairs, batch_size=128, normalize=True)
            
            # 批量更新
            for doc, score in zip(documents, scores):
                doc['rerank_score'] = float(score)
            
            # 排序并返回
            return sorted(documents, key=lambda x: x['rerank_score'], reverse=True)[:top_k]
            
        except Exception as e:
            print(f"❌ 重排序失败: {e}")
            return documents[:top_k]

    def _prepare_document_text_optimized(self, doc: Dict) -> str:
        """进一步优化的文本预处理"""
        # 使用生成器表达式减少内存占用
        parts = (
            f"{key}: {value}" 
            for key, value in [
                ('问题', doc.get('question')),
                ('答案', doc.get('standard_answer')), 
                ('内容', self._truncate_text(doc.get('raw_content', ''), 1000))
            ] 
            if value
        )
        
        return " | ".join(parts) or "无内容"

    def _truncate_text(self, text: str, max_length: int) -> str:
        """高效文本截断"""
        if len(text) <= max_length:
            return text
        return text[:max_length-3] + "..."

    def _prefilter_documents(self, documents: List[Dict], query: str, threshold: float = 0.1) -> List[Dict]:
        """预过滤文档，减少重排序数量"""
        # 基于原始分数进行简单过滤
        return sorted(
            [doc for doc in documents if doc.get('score', 0) > threshold],
            key=lambda x: x.get('score', 0),
            reverse=True
        )[:50]  # 只保留前50个进行重排序



class DummyReranker:
    """虚拟重排序器（用于测试）"""

    def __init__(self):
        print("⚠️  使用虚拟重排序器（仅用于测试）")

    def compute_score(self, query: str, document: str) -> float:
        """返回基于原始分数的模拟分数"""
        return 0.5

    def rerank_batch(self, query: str, documents: List[Dict], top_k: int = 5) -> List[Dict]:
        """模拟重排序过程"""
        if not documents:
            return []

        print(f"🔧 [虚拟] 对 {len(documents)} 个文档进行模拟重排序...")

        # 基于原始分数生成模拟的重排序分数
        for doc in documents:
            original_score = doc.get('score', 0.3)
            # 在原始分数基础上添加一些随机变化
            import random
            rerank_score = original_score + random.uniform(-0.1, 0.1)
            rerank_score = max(0.0, min(1.0, rerank_score))  # 限制在0-1之间

            doc['rerank_score'] = rerank_score
            doc['final_score'] = rerank_score

        # 按模拟的重排序分数排序
        reranked_results = sorted(
            documents,
            key=lambda x: x.get('rerank_score', 0),
            reverse=True
        )

        print(f"✅ [虚拟] 重排序完成，返回前 {top_k} 个结果")
        return reranked_results[:top_k]

    def _prepare_document_text(self, doc: Dict) -> str:
        """虚拟的文档准备方法"""
        return "虚拟文档内容"