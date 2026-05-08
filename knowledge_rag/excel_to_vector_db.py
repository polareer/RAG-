# -*- coding=utf-8 -*-
# @Time: 2025/10/21 14:10
# @Author: 邱楠
# @File: excel_to_vector_db.py.py
# @Software: PyCharm

import os
import pandas as pd
import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.preprocessing import normalize
import chromadb
from chromadb.config import Settings
import glob
import json
from tqdm import tqdm
from FlagEmbedding import FlagAutoModel

os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'


class ExcelToVectorDB:
    def __init__(self, model_name='BAAI/bge-small-zh', db_path="./vector_db", collection_name="qa_DL_EMS_J7"):
        """
        初始化向量数据库系统
        """
        print(f"正在加载模型: {model_name}")
        self.model = FlagAutoModel.from_finetuned(model_name, query_instruction_for_retrieval="Represent this sentence for searching relevant passages:", use_fp16=True)
        self.db_path = db_path
        self.collection_name = collection_name

        # 初始化Chroma客户端
        self.client = chromadb.PersistentClient(path=db_path)

        # 创建或获取集合 - 使用默认嵌入函数
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"description": "问答对向量数据库"}
        )
        print(f"✓ 向量数据库初始化完成! 使用集合: {collection_name}")

    def list_collections(self):
        """列出所有可用的集合"""
        collections = self.client.list_collections()
        collection_names = [col.name for col in collections]
        print(f"📁 数据库中的集合: {collection_names}")
        return collection_names

    def read_excel_files(self, excel_folder, file_pattern="*.xlsx"):
        """
        读取多个Excel文件中的问答对
        """
        print(f"正在读取Excel文件从: {excel_folder}")

        # 查找所有Excel文件
        excel_files = glob.glob(os.path.join(excel_folder, file_pattern))
        excel_files.extend(glob.glob(os.path.join(excel_folder, "*.xls")))

        if not excel_files:
            raise ValueError(f"在 {excel_folder} 中未找到Excel文件")

        print(f"找到 {len(excel_files)} 个Excel文件")

        all_qa_pairs = []

        for file_path in excel_files:
            print(f"正在处理: {os.path.basename(file_path)}")

            try:
                # 读取Excel文件
                excel_data = pd.read_excel(file_path)

                # 处理每一行数据
                for idx, row in excel_data.iterrows():
                    chunk_id = str(row["chunk_id"]).strip()
                    header = str(row["header"]).strip()
                    raw_content = str(row["content"]).strip()
                    standard_question = str(row["标准问题"]).strip()
                    extended_question = str(row["发散问题"]).strip()
                    standard_answer = str(row["客服答案"]).strip()
                    image_url = str(row["图片"]).strip()
                    file_source = str(row["文件来源"]).strip()
                    label = str(row["label"]).strip()

                    qa_pair = {
                        "chunk_id": chunk_id,
                        "header": header,
                        "raw_content": raw_content,
                        "standard_question": standard_question,
                        "extended_question": extended_question,
                        "standard_answer": standard_answer,
                        "image_url": image_url,
                        "file_source": file_source,
                        "label": label,
                        "row_index": idx
                    }
                    all_qa_pairs.append(qa_pair)

                print(
                    f"  ✓ 从 {os.path.basename(file_path)} 提取了 {len([p for p in all_qa_pairs if p['file_source'] == os.path.basename(file_path)])} 个问答对")

            except Exception as e:
                print(f"❌ 处理文件 {file_path} 时出错: {e}")
                continue

        print(f"✓ 总共提取了 {len(all_qa_pairs)} 个问答对")
        return all_qa_pairs

    def process_and_store_embeddings(self, excel_folder, collection_name, batch_size=100):
        """
        处理问答对并存储到向量数据库 - 简化版本
        """
        # 读取问答对
        qa_pairs = self.read_excel_files(excel_folder)

        if not qa_pairs:
            print("❌ 没有找到可用的问答对")
            return

        print("正在处理问答对并存储到数据库...")
        seen_questions = set()
        total_questions = 0

        for i in tqdm(range(0, len(qa_pairs), batch_size)):
            batch = qa_pairs[i:i + batch_size]

            # 准备问题和对应的元数据
            questions = []
            metadatas = []
            base_id = i * 1000

            for j, item in enumerate(batch):
                # 添加标准问题
                standard_question = item["standard_question"]
                if (standard_question and 
                    standard_question not in seen_questions and
                    len(standard_question.strip()) > 0):
                    
                    seen_questions.add(standard_question)
                    questions.append(standard_question)
                    metadatas.append({
                        "chunk_id": item["chunk_id"],
                        "header": item["header"],
                        "raw_content": item["raw_content"],
                        "standard_answer": item["standard_answer"],
                        "image_url": item["image_url"],
                        "file_source": item["file_source"],
                        "label": item["label"],
                        "row_index": item["row_index"],
                        "question_type": "standard"
                    })

                # 添加发散问题
                extended_question = item["extended_question"]
                if (extended_question and 
                    extended_question != 'nan' and 
                    extended_question not in seen_questions and
                    len(extended_question.strip()) > 0):
                    
                    seen_questions.add(extended_question)
                    questions.append(extended_question)
                    metadatas.append({
                        "chunk_id": item["chunk_id"],
                        "header": item["header"],
                        "raw_content": item["raw_content"],
                        "standard_answer": item["standard_answer"],
                        "image_url": item["image_url"],
                        "file_source": item["file_source"],
                        "label": item["label"],
                        "row_index": item["row_index"],
                        "question_type": "extended"
                    })

            if not questions:
                continue

            # 准备数据
            ids = [f"{collection_name}_{base_id + k}" for k in range(len(questions))]

            # 存储到向量数据库 - ChromaDB会自动调用嵌入函数
            try:
                # 自己算向量
                embeddings = self.model.encode(questions)
                print(embeddings)

                # 把向量显式写进去
                self.collection.add(
                    embeddings=embeddings,
                    documents=questions,
                    metadatas=metadatas,
                    ids=ids
                )
                total_questions += len(questions)
                print(f"✅ 存储了 {len(questions)} 个问题")
                
            except Exception as e:
                print(f"❌ 存储失败: {e}")
                continue

        print(f"✓ 成功存储 {total_questions} 个问题到向量数据库")
        
        # 验证存储结果
        self._verify_storage()
 
    def _add_in_small_batches(self, embeddings, documents, metadatas, ids, batch_size=10):
        """分批存储数据"""
        for j in range(0, len(documents), batch_size):
            end_idx = min(j + batch_size, len(documents))
            try:
                self.collection.add(
                    embeddings=embeddings[j:end_idx],
                    documents=documents[j:end_idx],
                    metadatas=metadatas[j:end_idx],
                    ids=ids[j:end_idx]
                )
                print(f"✅ 子批次存储了 {end_idx - j} 个问题")
            except Exception as e:
                print(f"❌ 子批次存储失败: {e}")

    def _verify_storage(self):
        """验证数据是否正确存储"""
        print("\n🔍 验证存储结果...")
        try:
            # 在 get() 方法中明确要求返回嵌入向量
            all_data = self.collection.get(include=['embeddings', 'documents', 'metadatas'])

            print("📊 存储验证结果:")
            print(f"  - IDs: {len(all_data.get('ids', []))}")
            
            # 安全地检查嵌入向量
            embeddings = all_data.get('embeddings')
            if embeddings is not None:
                # 检查是否是NumPy数组或其他数组类型
                if hasattr(embeddings, '__len__'):
                    # 安全地获取长度
                    try:
                        embeddings_count = len(embeddings)
                        print(f"  - 嵌入向量: {embeddings_count}")
                        
                        if embeddings_count > 0:
                            # 获取第一个嵌入向量并检查其维度
                            first_embedding = embeddings[0]
                            if hasattr(first_embedding, '__len__'):
                                embedding_dim = len(first_embedding)
                                print(f"✅ 嵌入向量数据存储成功! 向量维度: {embedding_dim}")
                                print(f"📝 样本文档: {all_data['documents'][0][:50]}...")
                            else:
                                print("❌ 嵌入向量格式不正确")
                        else:
                            print("❌ 嵌入向量数据为空")
                    except Exception as len_error:
                        print(f"❌ 获取嵌入向量长度时出错: {len_error}")
                else:
                    print("  - 嵌入向量: None (未找到嵌入向量数据)")
            else:
                print("  - 嵌入向量: None")
                
            print(f"  - 文档: {len(all_data.get('documents', []))}")
            print(f"  - 元数据: {len(all_data.get('metadatas', []))}")

        except Exception as e:
            print(f"❌ 验证存储失败: {e}")
            import traceback
            traceback.print_exc()

    def thoroughly_verify_embeddings(self, sample_size=5):
        """彻底验证嵌入向量存储"""
        print("\n🔍 彻底验证嵌入向量存储...")

        try:
            # 明确要求返回嵌入向量
            all_data = self.collection.get(include=['embeddings', 'documents', 'metadatas'])

            if not all_data.get('ids'):
                print("❌ 数据库中没有数据")
                return False

            # 安全地检查嵌入向量
            embeddings = all_data.get('embeddings')
            if embeddings is None:
                print("❌ 未找到嵌入向量数据")
                return False

            # 检查嵌入向量是否为空
            try:
                if len(embeddings) == 0:
                    print("❌ 嵌入向量数据为空")
                    return False
            except:
                print("❌ 无法获取嵌入向量长度")
                return False

            # 随机选择几个样本进行详细检查
            import random
            total_items = len(all_data['ids'])
            sample_indices = random.sample(range(total_items), min(sample_size, total_items))

            print(f"检查 {len(sample_indices)} 个样本的嵌入向量...")

            all_valid = True

            for i, idx in enumerate(sample_indices):
                embedding = embeddings[idx]
                document = all_data['documents'][idx]

                # 安全地检查嵌入向量是否有效
                try:
                    if hasattr(embedding, '__len__') and len(embedding) > 0:
                        # 如果是NumPy数组，转换为列表再获取长度
                        if hasattr(embedding, 'tolist'):
                            embedding_list = embedding.tolist()
                            embedding_len = len(embedding_list)
                        else:
                            embedding_len = len(embedding)
                        
                        doc_preview = document[:50] + "..." if len(document) > 50 else document
                        print(f"  ✅ 样本 {i + 1}: 文档='{doc_preview}', 嵌入向量长度={embedding_len}")
                    else:
                        print(f"  ❌ 样本 {i + 1}: 未找到有效的嵌入向量")
                        all_valid = False
                except Exception as check_error:
                    print(f"  ❌ 样本 {i + 1}: 检查嵌入向量时出错 - {check_error}")
                    all_valid = False

            if all_valid:
                print("✅ 所有样本的嵌入向量都正确存储!")
            else:
                print("⚠️  部分样本的嵌入向量可能有问题")

            return all_valid

        except Exception as e:
            print(f"❌ 验证失败: {e}")
            import traceback
            traceback.print_exc()
            return False

    def search_similar_questions(self, query, top_k=5, min_score=0.5):
        """
        搜索相似问题 - 简化版本
        """
        # 直接在向量数据库中搜索，ChromaDB会自动处理查询嵌入
        results = self.collection.query(
            query_texts=[query],  # 使用query_texts而不是query_embeddings
            n_results=top_k,
            include=['documents', 'metadatas', 'distances']
        )

        formatted_results = []
        if results['documents']:
            for i in range(len(results['documents'][0])):
                distance = results['distances'][0][i]
                score = 1 - distance  # 转换为相似度分数

                if score >= min_score:
                    formatted_results.append({
                        'question': results['documents'][0][i],
                        'chunk_id': results['metadatas'][0][i]['chunk_id'],
                        'header': results['metadatas'][0][i]['header'],
                        'raw_content': results['metadatas'][0][i]['raw_content'],
                        'standard_answer': results['metadatas'][0][i]['standard_answer'],
                        'image_url': results['metadatas'][0][i]['image_url'],
                        'file_source': results['metadatas'][0][i]['file_source'],
                        'label': results['metadatas'][0][i]['label'],
                        'score': float(score)
                    })

        return formatted_results

    def get_collection_stats(self):
        """获取集合统计信息"""
        return self.collection.count()

    def export_qa_data(self, output_file):
        """导出问答数据"""
        try:
            all_data = self.collection.get()

            if not all_data['ids']:
                print("❌ 数据库中没有数据")
                return

            qa_list = []
            for i in range(len(all_data['ids'])):
                # 安全地访问元数据
                metadata = all_data['metadatas'][i] if i < len(all_data['metadatas']) else {}

                qa_list.append({
                    "id": all_data['ids'][i],
                    "chunk_id": metadata.get('chunk_id', ''),
                    "header": metadata.get('header', ''),
                    "raw_content": metadata.get('raw_content', ''),
                    "question": all_data['documents'][i] if i < len(all_data['documents']) else '',
                    "standard_answer": metadata.get('standard_answer', ''),
                    "file_source": metadata.get('file_source', ''),
                    "label": metadata.get('label', ''),
                    "question_type": metadata.get('question_type', 'unknown'),
                    "image_url": metadata.get('image_url', '')
                })

            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(qa_list, f, ensure_ascii=False, indent=2)

            print(f"✓ 问答数据已导出到 {output_file}，共 {len(qa_list)} 条记录")

        except Exception as e:
            print(f"❌ 导出数据时出错: {e}")

def main():
    # 初始化系统
    vector_db = ExcelToVectorDB()

    # 指定Excel文件所在的文件夹
    excel_folder = "./诊修知识库问答对数据/解放自主国六发动机/J7"  # 修改为你的Excel文件夹路径

    # 处理Excel文件并存储到向量数据库
    vector_db.process_and_store_embeddings(excel_folder,collection_name="qa_DL_EMS_J7")

    # 显示统计信息
    count = vector_db.get_collection_stats()
    print(f"\n📊 向量数据库中的问答对数量: {count}")

    # 彻底验证嵌入向量存储
    vector_db.thoroughly_verify_embeddings(5)

    # 导出数据（可选）
    vector_db.export_qa_data(output_file="qa_data_export_J7.json")


if __name__ == "__main__":
    main()