import chromadb
from chromadb.config import Settings
import pandas as pd
import json

def diagnose_database(db_path="./vector_db"):
    """诊断ChromaDB数据库"""
    print("🔍 ChromaDB数据库诊断工具")
    print("=" * 60)
    
    try:
        client = chromadb.PersistentClient(path=db_path)
        print(f"✅ 成功连接到数据库: {db_path}")
        
        collections = client.list_collections()
        print(f"📁 集合数量: {len(collections)}")
        
        for collection in collections:
            print(f"\n{'='*40}")
            print(f"集合: {collection.name}")
            print(f"{'='*40}")
            
            try:
                # 1. 基本信息
                count = collection.count()
                print(f"📊 文档数量: {count}")
                
                if collection.metadata:
                    print(f"📋 元数据: {collection.metadata}")
                
                # 2. 尝试获取数据
                if count > 0:
                    print("\n🔍 测试数据获取...")
                    
                    # 测试不同limit
                    test_limits = [1, 5, 10, 50]
                    for limit in test_limits:
                        try:
                            if limit > count:
                                continue
                                
                            data = collection.get(limit=limit)
                            print(f"  ✅ limit={limit}: 成功获取 {len(data['ids'])} 个文档")
                            
                            # 检查数据质量
                            if len(data['ids']) > 0:
                                print(f"    示例ID: {data['ids'][0]}")
                                print(f"    示例内容长度: {len(data['documents'][0])}")
                                
                        except Exception as e:
                            print(f"  ❌ limit={limit}: 失败 - {str(e)}")
                            
                    # 3. 检查ID唯一性
                    if count <= 1000:  # 只检查小集合
                        try:
                            all_data = collection.get()
                            unique_ids = set(all_data['ids'])
                            print(f"\n🔑 ID唯一性检查:")
                            print(f"  总ID数: {len(all_data['ids'])}")
                            print(f"  唯一ID数: {len(unique_ids)}")
                            
                            if len(all_data['ids']) != len(unique_ids):
                                print("  ⚠️ 警告: 存在重复ID!")
                                
                                # 找出重复ID
                                from collections import Counter
                                id_counts = Counter(all_data['ids'])
                                duplicates = [id for id, count in id_counts.items() if count > 1]
                                print(f"  重复ID示例: {duplicates[:3]}")
                        
                        except Exception as e:
                            print(f"  ❌ ID检查失败: {e}")
                
                else:
                    print("📭 集合为空")
                    
            except Exception as e:
                print(f"❌ 集合诊断失败: {e}")
                
    except Exception as e:
        print(f"❌ 数据库连接失败: {e}")
    
    print(f"\n{'='*60}")
    print("诊断完成")

def repair_collection(collection_name, db_path="./vector_db"):
    """修复特定集合"""
    print(f"\n🔧 开始修复集合: {collection_name}")
    
    client = chromadb.PersistentClient(path=db_path)
    
    try:
        collection = client.get_collection(collection_name)
        count = collection.count()
        print(f"原始文档数: {count}")
        
        # 尝试分页获取所有有效数据
        valid_documents = []
        valid_metadatas = []
        valid_ids = []
        
        batch_size = 50
        retrieved = 0
        
        for offset in range(0, count, batch_size):
            try:
                batch = collection.get(
                    limit=batch_size,
                    offset=offset,
                    include=['documents', 'metadatas', 'ids']
                )
                
                if batch['ids']:
                    for i in range(len(batch['ids'])):
                        try:
                            # 验证数据
                            if (batch['ids'][i] and 
                                batch['documents'][i] and 
                                len(batch['documents'][i]) > 0):
                                
                                valid_documents.append(batch['documents'][i])
                                valid_metadatas.append(batch['metadatas'][i] if i < len(batch['metadatas']) else {})
                                valid_ids.append(batch['ids'][i])
                                retrieved += 1
                                
                        except:
                            continue
                            
            except Exception as e:
                print(f"  偏移 {offset} 获取失败: {e}")
                continue
        
        print(f"成功获取有效数据: {retrieved}/{count}")
        
        if retrieved > 0:
            # 创建新集合
            new_name = f"{collection_name}_repaired"
            print(f"创建新集合: {new_name}")
            
            # 删除旧集合（如果存在）
            try:
                client.delete_collection(new_name)
            except:
                pass
            
            new_collection = client.create_collection(
                name=new_name,
                metadata=collection.metadata
            )
            
            # 分批添加
            for i in range(0, retrieved, batch_size):
                end_idx = min(i + batch_size, retrieved)
                
                new_collection.add(
                    documents=valid_documents[i:end_idx],
                    metadatas=valid_metadatas[i:end_idx],
                    ids=[f"fixed_{id}" for id in valid_ids[i:end_idx]]
                )
            
            print(f"✅ 修复完成！新集合 '{new_name}' 包含 {retrieved} 个文档")
            
    except Exception as e:
        print(f"❌ 修复失败: {e}")

if __name__ == "__main__":
    diagnose_database()
    
    # 如果要修复特定集合
    # repair_collection("您的集合名称")