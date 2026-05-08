import time
from typing import Dict, List, Tuple

from .hybrid_search_db_query import HybridSearchDBQuery


class SearchEngine:
    def __init__(self):
        """初始化搜索引擎。"""
        self.system = HybridSearchDBQuery(
            use_semantic_analysis=True,
            use_reranker=True,
            spark_appid="17fd554e",
            spark_apikey="f6e09b7ea35d556c60c16bc8b06822ae",
            spark_apisecret="YzQwOWQ4M2U3NzM2ODYzYzE3ODI0M2M0",
        )

    def search(
        self,
        question: str,
        top_k_final: int = 5,
        min_score: float = 0.3,
        use_semantic: bool = True,
        fusion_method: str = "rerank",
        engine_model: str = None,
        vehicle_series: str = None,
        filter_label: str = None,
    ) -> Tuple[List[Dict], float, str]:
        """
        执行搜索。

        Returns:
            search_results: 搜索结果列表
            query_time: 查询耗时
            summary_info: 生成的最终答案
        """
        start_time = time.time()

        try:
            results = self.system.hybrid_search(
                question=question,
                top_k_vec=20,
                top_k_kw=20,
                top_k_final=top_k_final,
                min_score=min_score,
                use_semantic=use_semantic,
                fusion_method=fusion_method,
                engine_model=engine_model,
                vehicle_series=vehicle_series,
                filter_label=filter_label,
            )

            search_results: List[Dict] = []
            summary_info = None

            if results:
                last_item = results[-1]
                if isinstance(last_item, dict) and "generated_summary_answer" in last_item:
                    summary_info = last_item["generated_summary_answer"]
                    search_results = results[:-1]
                else:
                    search_results = results

            query_time = time.time() - start_time
            return search_results, query_time, summary_info

        except Exception as e:
            raise Exception(f"搜索过程中出现错误: {str(e)}")
