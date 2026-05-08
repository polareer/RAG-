import chromadb
# Chromadb向量数据库管理

db_path = "./vector_db"
client = chromadb.PersistentClient(path=db_path)

collections = client.list_collections()

print("现有Collections:")
for collection in collections:
    print(f"- {collection.name}: {collection.metadata}")

# client.delete_collection(name="qa_embeddings_1031")
# print("Collection已删除")

# for collection in collections:
#     client.delete_collection(name=collection.name)
#     print(f"已删除: {collection.name}")

# print("所有Collections已删除")

# 创建collection，metadata中添加中文描述
# collection = client.create_collection(
#     name="qa_DL_EMS_J7",  # 英文名称
#     metadata={"description": "解放自主国六发动机_J7", "language": "zh-CN"}
# )

# print(f"创建成功: {collection.name}")
# print(f"中文描述: {collection.metadata['description']}")

# 定义配置
configs = [
    ("qa_DL_EMS_J7", "解放自主国六发动机_J7"),
    ("qa_DL_EMS_YT", "解放自主国六发动机_鹰途"),
    ("qa_Econtrol", "锡柴_Econtrol"),
    ("qa_KANGMINGSI_QI", "康明斯天然气"),
    ("qa_KANGMINGSI_CHAIYOU", "康明斯柴油机"),
    ("qa_OH6", "潍柴天然气OH6")
]

# 批量创建
collections = {
    name: client.create_collection(
        name=name,
        metadata={"description": desc, "language": "zh-CN"}
    )
    for name, desc in configs
}

print(f"批量创建完成，共 {len(collections)} 个collection")
for name, coll in collections.items():
    print(f"✓ {name}: {coll.metadata['description']}")