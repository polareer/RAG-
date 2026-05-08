import streamlit as st
import chromadb
from chromadb.config import Settings
import os
import pandas as pd
import plotly.express as px
import json
import numpy as np
from datetime import datetime
import hashlib

# 页面配置
st.set_page_config(
    page_title="ChromaDB向量数据库管理平台",
    page_icon="🗃️",
    layout="wide"
)

# 初始化session state
if 'current_collection' not in st.session_state:
    st.session_state.current_collection = None
if 'edit_mode' not in st.session_state:
    st.session_state.edit_mode = False
if 'current_document' not in st.session_state:
    st.session_state.current_document = None
if 'operation_log' not in st.session_state:
    st.session_state.operation_log = []

# 标题和说明
st.title("🗃️ ChromaDB向量数据库管理平台")
st.markdown("---")

# 侧边栏配置
with st.sidebar:
    st.header("⚙️ 数据库配置")
    
    # 数据库路径选择
    db_path = st.text_input(
        "数据库路径",
        value="./vector_db",
        help="ChromaDB本地存储路径"
    )
    
    # 是否使用本地模式
    use_local = st.checkbox("使用本地模式", value=True)
    
    if not use_local:
        st.subheader("远程服务器配置")
        host = st.text_input("服务器地址", value="localhost")
        port = st.number_input("端口号", value=8000, min_value=1, max_value=65535)
    
    st.markdown("---")
    st.header("📊 快速操作")
    
    col1, col2 = st.columns(2)
    with col1:
        refresh = st.button("🔄 刷新", use_container_width=True)
    with col2:
        if st.button("🗑️ 清空日志", use_container_width=True):
            st.session_state.operation_log = []
            st.success("✅ 日志已清空")
            st.rerun()
    
    # 新增：创建集合表单
    st.markdown("---")
    st.header("➕ 创建新集合")
    
    with st.form("create_collection_form"):
        new_collection_name = st.text_input("集合名称", placeholder="例如：qa_collection")
        new_collection_desc = st.text_area("集合描述", placeholder="输入集合描述...")
        
        if st.form_submit_button("🚀 创建集合"):
            if new_collection_name:
                try:
                    client = connect_database(db_path, use_local)
                    client.create_collection(
                        name=new_collection_name,
                        metadata={"description": new_collection_desc}
                    )
                    st.success(f"✅ 集合 '{new_collection_name}' 创建成功！")
                    st.session_state.operation_log.append({
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "action": "创建集合",
                        "details": f"集合: {new_collection_name}"
                    })
                    st.rerun()
                except Exception as e:
                    st.error(f"❌ 创建失败: {str(e)}")
            else:
                st.warning("⚠️ 请输入集合名称")
    
    st.markdown("---")
    st.caption("💡 提示：这是一个完整的CRUD管理界面")

# 连接数据库
@st.cache_resource
def connect_database(db_path, use_local=True, host=None, port=None):
    """连接数据库"""
    try:
        if use_local:
            client = chromadb.PersistentClient(
                path=db_path,
                settings=Settings(anonymized_telemetry=False)
            )
            st.sidebar.success(f"✅ 已连接本地数据库: {db_path}")
        else:
            client = chromadb.HttpClient(
                host=host,
                port=port
            )
            st.sidebar.success(f"✅ 已连接远程服务器: {host}:{port}")
        
        return client
    except Exception as e:
        st.sidebar.error(f"❌ 连接失败: {str(e)}")
        return None

# 工具函数
def generate_document_id(content, metadata={}):
    """生成文档ID"""
    content_str = f"{content}{json.dumps(metadata, sort_keys=True)}"
    return hashlib.md5(content_str.encode()).hexdigest()[:16]

def add_to_log(action, details):
    """添加操作日志"""
    st.session_state.operation_log.append({
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "action": action,
        "details": details
    })

def validate_document_data(document, metadata):
    """验证文档数据"""
    errors = []
    
    if not document or len(document.strip()) == 0:
        errors.append("文档内容不能为空")
    
    if len(document) > 10000:
        errors.append("文档内容过长（限制10000字符）")
    
    try:
        json.dumps(metadata)  # 测试元数据是否可序列化
    except:
        errors.append("元数据格式不正确")
    
    return errors

# 连接数据库
client = connect_database(db_path, use_local)

if client is None:
    st.error("无法连接数据库，请检查配置")
    st.stop()

# 主界面
tab1, tab2, tab3, tab4, tab5 = st.tabs(["📁 集合管理", "➕ 文档操作", "🔍 文档浏览", "📈 统计分析", "⚙️ 系统信息"])

# ==================== TAB 1: 集合管理 ====================
with tab1:
    st.header("📁 集合管理")
    
    try:
        collections = client.list_collections()
        
        if not collections:
            st.info("📭 数据库中没有集合")
            st.markdown("### 🆕 创建您的第一个集合")
            st.info("在侧边栏的'创建新集合'区域创建您的第一个集合")
        else:
            # 集合概览
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("集合总数", len(collections))
            with col2:
                total_docs = sum(coll.count() for coll in collections)
                st.metric("文档总数", total_docs)
            with col3:
                avg_docs = total_docs // len(collections) if collections else 0
                st.metric("平均文档数", avg_docs)
            with col4:
                if st.button("📤 导出所有", use_container_width=True):
                    # 导出所有集合
                    all_data = {}
                    for coll in collections:
                        try:
                            coll_data = coll.get()
                            all_data[coll.name] = {
                                "metadata": coll.metadata,
                                "count": len(coll_data['ids']),
                                "sample": coll_data['documents'][:3] if coll_data['documents'] else []
                            }
                        except:
                            continue
                    
                    export_filename = f"all_collections_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                    with open(export_filename, 'w', encoding='utf-8') as f:
                        json.dump(all_data, f, ensure_ascii=False, indent=2)
                    
                    with open(export_filename, 'r', encoding='utf-8') as f:
                        st.download_button(
                            label="📥 下载导出文件",
                            data=f,
                            file_name=export_filename,
                            mime="application/json"
                        )
                    
                    add_to_log("导出所有集合", f"导出到 {export_filename}")
            
            st.markdown("---")
            
            # 集合详情表格
            st.subheader("集合列表")
            
            # 搜索和过滤
            search_col1, search_col2, search_col3 = st.columns([2, 1, 1])
            with search_col1:
                search_term = st.text_input("🔍 搜索集合名称", placeholder="输入关键词...")
            with search_col2:
                sort_by = st.selectbox("排序方式", ["名称", "文档数"], index=0)
            with search_col3:
                min_docs = st.number_input("最小文档数", min_value=0, value=0)
            
            # 过滤集合
            filtered_collections = collections
            if search_term:
                filtered_collections = [c for c in filtered_collections if search_term.lower() in c.name.lower()]
            if min_docs > 0:
                filtered_collections = [c for c in filtered_collections if c.count() >= min_docs]
            
            # 排序
            if sort_by == "文档数":
                filtered_collections.sort(key=lambda x: x.count(), reverse=True)
            else:
                filtered_collections.sort(key=lambda x: x.name.lower())
            
            # 显示表格
            if filtered_collections:
                collections_data = []
                for coll in filtered_collections:
                    collections_data.append({
                        "集合名称": coll.name,
                        "文档数量": coll.count(),
                        "创建时间": coll.metadata.get("created", "未知") if coll.metadata else "未知",
                        "描述": coll.metadata.get("description", "") if coll.metadata else ""
                    })
                
                df_collections = pd.DataFrame(collections_data)
                st.dataframe(
                    df_collections,
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "集合名称": st.column_config.TextColumn(width="medium"),
                        "文档数量": st.column_config.NumberColumn(width="small"),
                        "描述": st.column_config.TextColumn(width="large")
                    }
                )
                
                # 批量操作
                st.markdown("### 🛠️ 批量操作")
                col_op1, col_op2, col_op3 = st.columns(3)
                
                with col_op1:
                    if st.button("🗑️ 删除空集合", use_container_width=True):
                        empty_collections = [c for c in collections if c.count() == 0]
                        if empty_collections:
                            for coll in empty_collections:
                                try:
                                    client.delete_collection(coll.name)
                                    add_to_log("删除空集合", f"删除集合: {coll.name}")
                                except:
                                    pass
                            st.success(f"✅ 已删除 {len(empty_collections)} 个空集合")
                            st.rerun()
                        else:
                            st.info("没有空集合")
                
                with col_op2:
                    if st.button("🔄 重建索引", use_container_width=True):
                        st.info("重建索引功能需要数据库支持")
                
                with col_op3:
                    if st.button("📊 生成统计报告", use_container_width=True):
                        # 生成详细报告
                        report_data = {
                            "生成时间": datetime.now().isoformat(),
                            "集合总数": len(collections),
                            "文档总数": total_docs,
                            "集合详情": []
                        }
                        
                        for coll in collections:
                            coll_info = {
                                "name": coll.name,
                                "count": coll.count(),
                                "metadata": coll.metadata
                            }
                            report_data["集合详情"].append(coll_info)
                        
                        report_filename = f"db_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                        with open(report_filename, 'w', encoding='utf-8') as f:
                            json.dump(report_data, f, ensure_ascii=False, indent=2)
                        
                        with open(report_filename, 'r', encoding='utf-8') as f:
                            st.download_button(
                                label="📥 下载统计报告",
                                data=f,
                                file_name=report_filename,
                                mime="application/json"
                            )
                        
                        add_to_log("生成统计报告", f"报告文件: {report_filename}")
                
                # 单个集合操作
                st.markdown("---")
                st.subheader("📋 集合详情与操作")
                
                selected_collection_name = st.selectbox(
                    "选择集合进行操作",
                    [coll.name for coll in filtered_collections],
                    key="collection_select_tab1"
                )
                
                if selected_collection_name:
                    selected_collection = client.get_collection(selected_collection_name)
                    
                    # 集合信息卡片
                    info_col1, info_col2, info_col3 = st.columns(3)
                    with info_col1:
                        st.metric("集合名称", selected_collection.name)
                    with info_col2:
                        st.metric("文档数量", selected_collection.count())
                    with info_col3:
                        if selected_collection.metadata:
                            st.write("**描述:**")
                            st.write(selected_collection.metadata.get("description", "无"))
                        else:
                            st.write("**无元数据**")
                    
                    # 操作按钮
                    op_col1, op_col2, op_col3, op_col4 = st.columns(4)
                    
                    with op_col1:
                        if st.button("📝 编辑元数据", key=f"edit_meta_{selected_collection_name}", use_container_width=True):
                            st.session_state.edit_mode = True
                            st.session_state.current_collection = selected_collection_name
                            st.rerun()
                    
                    with op_col2:
                        if st.button("📂 浏览文档", key=f"view_docs_{selected_collection_name}", use_container_width=True):
                            st.session_state.current_collection = selected_collection_name
                            st.switch_page("🔍 文档浏览")
                    
                    with op_col3:
                        if st.button("📥 导出集合", key=f"export_{selected_collection_name}", use_container_width=True):
                            try:
                                all_data = selected_collection.get()
                                export_dict = {
                                    "collection_name": selected_collection.name,
                                    "metadata": selected_collection.metadata,
                                    "total_documents": len(all_data['ids']),
                                    "documents": all_data['documents'],
                                    "metadatas": all_data['metadatas'],
                                    "ids": all_data['ids']
                                }
                                
                                export_filename = f"{selected_collection.name}_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                                with open(export_filename, 'w', encoding='utf-8') as f:
                                    json.dump(export_dict, f, ensure_ascii=False, indent=2)
                                
                                with open(export_filename, 'r', encoding='utf-8') as f:
                                    st.download_button(
                                        label="📥 下载文件",
                                        data=f,
                                        file_name=export_filename,
                                        mime="application/json",
                                        use_container_width=True
                                    )
                                
                                add_to_log("导出集合", f"集合: {selected_collection.name}")
                            except Exception as e:
                                st.error(f"导出失败: {e}")
                    
                    with op_col4:
                        if st.button("🗑️ 删除集合", key=f"delete_{selected_collection_name}", type="secondary", use_container_width=True):
                            confirm = st.checkbox(f"确认删除集合 '{selected_collection_name}'？此操作不可恢复！")
                            if confirm and st.button("⚠️ 确认删除", key=f"confirm_delete_{selected_collection_name}", type="primary"):
                                try:
                                    client.delete_collection(selected_collection_name)
                                    st.success(f"✅ 集合 '{selected_collection_name}' 已删除")
                                    add_to_log("删除集合", f"集合: {selected_collection_name}")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"删除失败: {e}")
                    
                    # 文档预览
                    if selected_collection.count() > 0:
                        st.markdown("### 📄 文档预览")
                        preview_limit = st.slider("预览数量", 1, 20, 5, key=f"preview_{selected_collection_name}")
                        
                        try:
                            samples = selected_collection.get(limit=preview_limit)
                            preview_data = []
                            
                            for i in range(len(samples['ids'])):
                                preview_data.append({
                                    "ID": samples['ids'][i],
                                    "文档内容": samples['documents'][i][:100] + "..." if len(samples['documents'][i]) > 100 else samples['documents'][i],
                                    "元数据": json.dumps(samples['metadatas'][i], ensure_ascii=False) if i < len(samples['metadatas']) else "{}",
                                    "长度": len(samples['documents'][i])
                                })
                            
                            preview_df = pd.DataFrame(preview_data)
                            st.dataframe(preview_df, use_container_width=True, hide_index=True)
                        except Exception as e:
                            st.error(f"获取文档失败: {e}")
            
            else:
                st.info("没有找到符合条件的集合")
    
    except Exception as e:
        st.error(f"获取集合列表失败: {str(e)}")

# ==================== TAB 2: 文档操作 (CRUD) ====================
with tab2:
    st.header("➕ 文档操作")
    
    try:
        collections = client.list_collections()
        
        if not collections:
            st.info("📭 数据库中没有集合，请在集合管理页面创建集合")
        else:
            # 选择集合
            collection_names = [coll.name for coll in collections]
            selected_collection_name = st.selectbox(
                "选择集合",
                collection_names,
                key="collection_select_tab2"
            )
            
            if selected_collection_name:
                collection = client.get_collection(selected_collection_name)
                st.session_state.current_collection = selected_collection_name
                
                # 操作选择
                operation = st.radio(
                    "选择操作",
                    ["新增文档", "批量导入", "编辑文档", "删除文档"],
                    horizontal=True
                )
                
                st.markdown("---")
                
                # 新增文档
                if operation == "新增文档":
                    st.subheader("📝 新增文档")
                    
                    with st.form("add_document_form"):
                        col_doc1, col_doc2 = st.columns([3, 1])
                        
                        with col_doc1:
                            document_content = st.text_area(
                                "文档内容",
                                height=150,
                                placeholder="输入文档内容...",
                                key="new_doc_content"
                            )
                        
                        with col_doc2:
                            document_id = st.text_input(
                                "文档ID（可选）",
                                placeholder="留空自动生成",
                                key="new_doc_id"
                            )
                            embedding_model = st.selectbox(
                                "嵌入模型",
                                ["自动", "自定义向量"],
                                key="embedding_model"
                            )
                        
                        # 元数据编辑
                        st.subheader("📋 元数据")
                        metadata_col1, metadata_col2 = st.columns(2)
                        
                        with metadata_col1:
                            metadata_key = st.text_input("键", placeholder="例如：category")
                            metadata_value = st.text_input("值", placeholder="例如：technical")
                            
                            if st.button("➕ 添加元数据", key="add_metadata"):
                                if metadata_key:
                                    if 'metadata_dict' not in st.session_state:
                                        st.session_state.metadata_dict = {}
                                    st.session_state.metadata_dict[metadata_key] = metadata_value
                                    st.success(f"✅ 已添加: {metadata_key} = {metadata_value}")
                        
                        with metadata_col2:
                            if 'metadata_dict' in st.session_state and st.session_state.metadata_dict:
                                st.write("已添加的元数据:")
                                for k, v in st.session_state.metadata_dict.items():
                                    st.code(f"{k}: {v}")
                                
                                if st.button("🗑️ 清空元数据", key="clear_metadata"):
                                    st.session_state.metadata_dict = {}
                                    st.rerun()
                        
                        # 自定义嵌入向量
                        if embedding_model == "自定义向量":
                            st.subheader("🔢 自定义嵌入向量")
                            embedding_input = st.text_area(
                                "嵌入向量（逗号分隔的浮点数）",
                                placeholder="例如: 0.1, 0.2, 0.3, ...",
                                height=100
                            )
                        
                        # 提交按钮
                        submit_col1, submit_col2 = st.columns([1, 3])
                        with submit_col1:
                            submit_button = st.form_submit_button("🚀 提交文档", use_container_width=True)
                        
                        if submit_button:
                            # 验证数据
                            errors = validate_document_data(document_content, st.session_state.get('metadata_dict', {}))
                            
                            if errors:
                                for error in errors:
                                    st.error(error)
                            else:
                                try:
                                    # 准备数据
                                    doc_id = document_id if document_id else generate_document_id(document_content)
                                    metadata = st.session_state.get('metadata_dict', {})
                                    metadata["created"] = datetime.now().isoformat()
                                    metadata["created_by"] = "admin"
                                    
                                    # 添加文档
                                    if embedding_model == "自定义向量" and embedding_input:
                                        try:
                                            embedding = [float(x.strip()) for x in embedding_input.split(',')]
                                            collection.add(
                                                documents=[document_content],
                                                metadatas=[metadata],
                                                ids=[doc_id],
                                                embeddings=[embedding]
                                            )
                                        except:
                                            st.warning("嵌入向量格式错误，使用默认嵌入")
                                            collection.add(
                                                documents=[document_content],
                                                metadatas=[metadata],
                                                ids=[doc_id]
                                            )
                                    else:
                                        collection.add(
                                            documents=[document_content],
                                            metadatas=[metadata],
                                            ids=[doc_id]
                                        )
                                    
                                    st.success(f"✅ 文档添加成功！ID: {doc_id}")
                                    add_to_log("新增文档", f"集合: {selected_collection_name}, ID: {doc_id}")
                                    
                                    # 清空表单
                                    st.session_state.metadata_dict = {}
                                    st.rerun()
                                    
                                except Exception as e:
                                    st.error(f"❌ 添加失败: {str(e)}")
                
                # 批量导入
                elif operation == "批量导入":
                    st.subheader("📦 批量导入")
                    
                    import_option = st.radio(
                        "导入方式",
                        ["JSON文件", "CSV文件", "手动输入"],
                        horizontal=True
                    )
                    
                    if import_option == "JSON文件":
                        uploaded_file = st.file_uploader("选择JSON文件", type=['json'])
                        
                        if uploaded_file:
                            try:
                                data = json.load(uploaded_file)
                                
                                if isinstance(data, list):
                                    # 处理列表格式
                                    documents = []
                                    metadatas = []
                                    ids = []
                                    
                                    for item in data:
                                        if isinstance(item, dict):
                                            if 'document' in item:
                                                documents.append(item['document'])
                                                metadatas.append(item.get('metadata', {}))
                                                ids.append(item.get('id', generate_document_id(item['document'], item.get('metadata', {}))))
                                        
                                    if documents:
                                        st.write(f"准备导入 {len(documents)} 个文档")
                                        
                                        if st.button("开始导入"):
                                            try:
                                                collection.add(
                                                    documents=documents,
                                                    metadatas=metadatas,
                                                    ids=ids
                                                )
                                                st.success(f"✅ 成功导入 {len(documents)} 个文档")
                                                add_to_log("批量导入", f"集合: {selected_collection_name}, 数量: {len(documents)}")
                                            except Exception as e:
                                                st.error(f"导入失败: {str(e)}")
                                
                            except Exception as e:
                                st.error(f"文件解析失败: {str(e)}")
                    
                    elif import_option == "CSV文件":
                        uploaded_file = st.file_uploader("选择CSV文件", type=['csv'])
                        
                        if uploaded_file:
                            try:
                                df = pd.read_csv(uploaded_file)
                                st.write("文件预览:")
                                st.dataframe(df.head())
                                
                                # 列映射
                                st.subheader("列映射配置")
                                
                                col1, col2, col3 = st.columns(3)
                                with col1:
                                    doc_col = st.selectbox("文档内容列", df.columns.tolist())
                                with col2:
                                    id_col = st.selectbox("ID列", ["自动生成"] + df.columns.tolist())
                                with col3:
                                    metadata_cols = st.multiselect("元数据列", df.columns.tolist())
                                
                                if st.button("开始导入"):
                                    documents = df[doc_col].astype(str).tolist()
                                    
                                    if id_col == "自动生成":
                                        ids = [generate_document_id(doc) for doc in documents]
                                    else:
                                        ids = df[id_col].astype(str).tolist()
                                    
                                    metadatas = []
                                    for _, row in df.iterrows():
                                        metadata = {}
                                        for col in metadata_cols:
                                            metadata[col] = str(row[col])
                                        metadata["import_time"] = datetime.now().isoformat()
                                        metadatas.append(metadata)
                                    
                                    try:
                                        collection.add(
                                            documents=documents,
                                            metadatas=metadatas,
                                            ids=ids
                                        )
                                        st.success(f"✅ 成功导入 {len(documents)} 个文档")
                                        add_to_log("批量导入CSV", f"集合: {selected_collection_name}, 数量: {len(documents)}")
                                    except Exception as e:
                                        st.error(f"导入失败: {str(e)}")
                                
                            except Exception as e:
                                st.error(f"文件解析失败: {str(e)}")
                    
                    elif import_option == "手动输入":
                        st.subheader("📝 手动批量输入")
                        
                        batch_input = st.text_area(
                            "输入文档（每行一个文档）",
                            height=200,
                            placeholder="每行输入一个文档内容..."
                        )
                        
                        metadata_prefix = st.text_input("元数据前缀（可选）", placeholder="例如: doc_")
                        
                        if batch_input and st.button("导入"):
                            documents = [line.strip() for line in batch_input.split('\n') if line.strip()]
                            
                            ids = []
                            metadatas = []
                            
                            for i, doc in enumerate(documents):
                                doc_id = f"{metadata_prefix}{i+1}" if metadata_prefix else generate_document_id(doc)
                                ids.append(doc_id)
                                metadatas.append({
                                    "batch_index": i+1,
                                    "import_time": datetime.now().isoformat()
                                })
                            
                            try:
                                collection.add(
                                    documents=documents,
                                    metadatas=metadatas,
                                    ids=ids
                                )
                                st.success(f"✅ 成功导入 {len(documents)} 个文档")
                                add_to_log("手动批量导入", f"集合: {selected_collection_name}, 数量: {len(documents)}")
                            except Exception as e:
                                st.error(f"导入失败: {str(e)}")
                
                # 编辑文档
                elif operation == "编辑文档":
                    st.subheader("✏️ 编辑文档")
                    
                    # 搜索要编辑的文档
                    search_query = st.text_input("🔍 搜索文档内容", placeholder="输入关键词查找文档...")
                    
                    if search_query:
                        try:
                            results = collection.query(
                                query_texts=[search_query],
                                n_results=10,
                                include=['documents', 'metadatas', 'distances']
                            )
                            
                            if results['documents']:
                                # 显示搜索结果
                                search_results = []
                                for i in range(len(results['documents'][0])):
                                    search_results.append({
                                        "ID": results['ids'][0][i],
                                        "文档内容": results['documents'][0][i][:100] + "..." if len(results['documents'][0][i]) > 100 else results['documents'][0][i],
                                        "相似度": f"{1 - results['distances'][0][i]:.3f}",
                                        "元数据": results['metadatas'][0][i]
                                    })
                                
                                df_results = pd.DataFrame(search_results)
                                st.dataframe(df_results, use_container_width=True)
                                
                                # 选择要编辑的文档
                                selected_doc_id = st.selectbox("选择要编辑的文档", df_results["ID"].tolist())
                                
                                if selected_doc_id:
                                    # 获取文档详情
                                    doc_data = collection.get(ids=[selected_doc_id])
                                    
                                    if doc_data['documents']:
                                        with st.form("edit_document_form"):
                                            st.write("### 编辑文档")
                                            
                                            # 文档内容
                                            edited_content = st.text_area(
                                                "文档内容",
                                                value=doc_data['documents'][0],
                                                height=150
                                            )
                                            
                                            # 元数据编辑
                                            st.write("### 编辑元数据")
                                            metadata = doc_data['metadatas'][0] if doc_data['metadatas'] else {}
                                            
                                            edited_metadata = {}
                                            for key in list(metadata.keys()):
                                                if key not in ['created', 'updated']:
                                                    edited_metadata[key] = st.text_input(
                                                        f"元数据: {key}",
                                                        value=str(metadata[key])
                                                    )
                                            
                                            # 添加新元数据
                                            st.write("### 添加新元数据")
                                            new_key = st.text_input("新键名")
                                            new_value = st.text_input("新值")
                                            
                                            if st.button("➕ 添加"):
                                                if new_key:
                                                    edited_metadata[new_key] = new_value
                                                    st.success(f"已添加: {new_key}")
                                            
                                            # 更新时间戳
                                            edited_metadata["updated"] = datetime.now().isoformat()
                                            
                                            if st.form_submit_button("💾 保存修改"):
                                                try:
                                                    # 更新文档
                                                    collection.update(
                                                        ids=[selected_doc_id],
                                                        documents=[edited_content],
                                                        metadatas=[edited_metadata]
                                                    )
                                                    
                                                    st.success("✅ 文档更新成功！")
                                                    add_to_log("编辑文档", f"集合: {selected_collection_name}, ID: {selected_doc_id}")
                                                except Exception as e:
                                                    st.error(f"更新失败: {str(e)}")
                        except Exception as e:
                            st.error(f"搜索失败: {str(e)}")
                    else:
                        st.info("请输入搜索关键词查找要编辑的文档")
                
                # 删除文档
                elif operation == "删除文档":
                    st.subheader("🗑️ 删除文档")
                    
                    delete_option = st.radio(
                        "删除方式",
                        ["按ID删除", "批量删除", "清空集合"],
                        horizontal=True
                    )
                    
                    if delete_option == "按ID删除":
                        doc_id = st.text_input("输入要删除的文档ID")
                        
                        if doc_id and st.button("查找文档", key="find_doc"):
                            try:
                                doc_data = collection.get(ids=[doc_id])
                                if doc_data['documents']:
                                    st.write("找到文档:")
                                    st.write(f"**内容:** {doc_data['documents'][0][:200]}...")
                                    
                                    if st.button("⚠️ 确认删除", type="primary"):
                                        collection.delete(ids=[doc_id])
                                        st.success(f"✅ 文档 {doc_id} 已删除")
                                        add_to_log("删除文档", f"集合: {selected_collection_name}, ID: {doc_id}")
                                        st.rerun()
                                else:
                                    st.warning("未找到文档")
                            except Exception as e:
                                st.error(f"查找失败: {str(e)}")
                    
                    elif delete_option == "批量删除":
                        batch_ids = st.text_area(
                            "输入要删除的文档ID（每行一个）",
                            height=100,
                            placeholder="每行输入一个文档ID"
                        )
                        
                        if batch_ids:
                            ids_list = [id.strip() for id in batch_ids.split('\n') if id.strip()]
                            st.write(f"准备删除 {len(ids_list)} 个文档")
                            
                            confirm = st.checkbox("确认批量删除")
                            if confirm and st.button("⚠️ 执行批量删除", type="primary"):
                                try:
                                    collection.delete(ids=ids_list)
                                    st.success(f"✅ 成功删除 {len(ids_list)} 个文档")
                                    add_to_log("批量删除", f"集合: {selected_collection_name}, 数量: {len(ids_list)}")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"删除失败: {str(e)}")
                    
                    elif delete_option == "清空集合":
                        st.warning("⚠️ 危险操作：这将删除集合中的所有文档！")
                        
                        confirm = st.checkbox("我确认要清空整个集合")
                        if confirm:
                            collection_count = collection.count()
                            st.error(f"这将删除 {collection_count} 个文档！")
                            
                            if st.button("🚨 确认清空集合", type="primary"):
                                try:
                                    # 获取所有ID然后删除
                                    all_data = collection.get()
                                    if all_data['ids']:
                                        collection.delete(ids=all_data['ids'])
                                        st.success(f"✅ 已清空集合，删除 {len(all_data['ids'])} 个文档")
                                        add_to_log("清空集合", f"集合: {selected_collection_name}, 数量: {len(all_data['ids'])}")
                                        st.rerun()
                                except Exception as e:
                                    st.error(f"清空失败: {str(e)}")
    
    except Exception as e:
        st.error(f"操作失败: {str(e)}")

# ==================== TAB 3: 文档浏览 ====================
# 在文档浏览部分的获取数据代码前添加修复函数
def safe_get_collection_data(collection, limit, offset):
    """安全获取集合数据，处理ID格式问题"""
    try:
        # 方法1：尝试正常获取
        return collection.get(
            limit=limit,
            offset=offset,
            include=['documents', 'metadatas']
        )
    except Exception as e:
        st.warning(f"正常获取失败，尝试替代方案: {e}")
        
        try:
            # 方法2：不使用offset，通过ID直接获取
            # 先获取所有ID
            all_ids = collection.get(include=['ids'])['ids']
            
            if not all_ids:
                return {'documents': [], 'metadatas': [], 'ids': []}
            
            # 计算要获取的ID范围
            start_idx = offset
            end_idx = min(offset + limit, len(all_ids))
            
            if start_idx >= len(all_ids):
                return {'documents': [], 'metadatas': [], 'ids': []}
            
            # 获取指定范围的ID
            target_ids = all_ids[start_idx:end_idx]
            
            # 批量获取这些ID的数据
            results = collection.get(
                ids=target_ids,
                include=['documents', 'metadatas']
            )
            
            return results
            
        except Exception as e2:
            st.error(f"替代方案也失败: {e2}")
            
            # 方法3：逐个获取
            st.info("尝试逐个获取文档...")
            
            docs = []
            metas = []
            ids = []
            
            # 先获取所有ID
            try:
                all_ids = collection.get(include=['ids'])['ids']
                
                for i in range(offset, min(offset + limit, len(all_ids))):
                    try:
                        if i < len(all_ids):
                            doc_id = all_ids[i]
                            result = collection.get(
                                ids=[doc_id],
                                include=['documents', 'metadatas']
                            )
                            
                            if result['documents']:
                                docs.append(result['documents'][0])
                                metas.append(result['metadatas'][0] if result['metadatas'] else {})
                                ids.append(doc_id)
                    except:
                        continue
                
                return {'documents': docs, 'metadatas': metas, 'ids': ids}
                
            except Exception as e3:
                st.error(f"逐个获取失败: {e3}")
                return {'documents': [], 'metadatas': [], 'ids': []}

# 修改原来的获取数据代码
with tab3:
    st.header("🔍 文档浏览")
    
    try:
        collections = client.list_collections()
        if not collections:
            st.info("请先在集合管理页面创建集合")
        else:
            collection_names = [coll.name for coll in collections]
            
            if st.session_state.current_collection and st.session_state.current_collection in collection_names:
                default_index = collection_names.index(st.session_state.current_collection)
            else:
                default_index = 0
            
            selected_collection = st.selectbox(
                "选择要浏览的集合",
                collection_names,
                index=default_index
            )
            
            if selected_collection:
                collection = client.get_collection(selected_collection)
                total_docs = collection.count()
                
                st.write(f"**集合:** {selected_collection}")
                st.write(f"**文档总数:** {total_docs}")
                
                # 添加ID格式检查
                try:
                    sample_ids = collection.get(limit=1, include=['ids'])['ids']
                    if sample_ids:
                        st.write(f"**ID格式示例:** {sample_ids[0]}")
                except:
                    pass
                
                # 分页浏览
                if total_docs > 0:
                    # 分页控制
                    items_per_page = st.slider("每页显示文档数", 10, 100, 20)
                    total_pages = (total_docs + items_per_page - 1) // items_per_page
                    
                    page = st.number_input("页码", 1, total_pages, 1)
                    start_idx = (page - 1) * items_per_page
                    end_idx = min(start_idx + items_per_page, total_docs)
                    
                    # 使用安全的获取方法
                    docs_data = safe_get_collection_data(
                        collection, 
                        items_per_page, 
                        start_idx
                    )
                    
                    # 显示数据
                    if docs_data['documents']:
                        # 创建数据框
                        display_data = []
                        for i in range(len(docs_data['ids'])):
                            doc_info = {
                                "ID": docs_data['ids'][i],
                                "文档内容": docs_data['documents'][i],
                                "内容长度": len(docs_data['documents'][i]),
                                "元数据": json.dumps(docs_data['metadatas'][i], ensure_ascii=False) if i < len(docs_data['metadatas']) else "{}"
                            }
                            display_data.append(doc_info)
                        
                        df = pd.DataFrame(display_data)
                        
                        # 搜索过滤
                        search_term = st.text_input("🔍 搜索文档内容")
                        if search_term:
                            df = df[df['文档内容'].str.contains(search_term, case=False, na=False)]
                        
                        # 显示表格
                        st.dataframe(
                            df,
                            use_container_width=True,
                            column_config={
                                "文档内容": st.column_config.TextColumn(
                                    "文档内容",
                                    width="large"
                                ),
                                "元数据": st.column_config.TextColumn(
                                    "元数据",
                                    width="medium"
                                )
                            }
                        )
                        
                        # 分页信息
                        st.caption(f"显示第 {start_idx+1} 到 {end_idx} 条记录，共 {total_docs} 条")
                        
                    else:
                        st.info("没有文档数据或获取失败")
                        
                else:
                    st.info("该集合没有文档")
    except Exception as e:
        st.error(f"加载集合失败: {str(e)}")

# ==================== TAB 4: 统计分析 ====================
with tab4:
    st.header("📈 统计分析")
    
    try:
        collections = client.list_collections()
        
        if not collections:
            st.info("没有数据可供分析")
        else:
            # 收集统计信息
            stats_data = []
            for coll in collections:
                try:
                    count = coll.count()
                    stats_data.append({
                        "集合名称": coll.name,
                        "文档数量": count,
                        "是否有元数据": bool(coll.metadata)
                    })
                except:
                    continue
            
            if stats_data:
                df_stats = pd.DataFrame(stats_data)
                
                # 显示统计表
                col1, col2 = st.columns(2)
                
                with col1:
                    st.subheader("集合统计")
                    st.dataframe(df_stats, use_container_width=True)
                
                with col2:
                    st.subheader("文档分布")
                    if len(df_stats) > 0:
                        fig = px.pie(
                            df_stats,
                            values='文档数量',
                            names='集合名称',
                            title='各集合文档数量分布'
                        )
                        st.plotly_chart(fig, use_container_width=True)
                
                # 详细分析
                st.subheader("详细分析")
                selected_collection = st.selectbox(
                    "选择集合进行详细分析",
                    [coll.name for coll in collections]
                )
                
                if selected_collection:
                    collection = client.get_collection(selected_collection)
                    
                    # 获取样本数据进行分析
                    try:
                        samples = collection.get(limit=100)  # 分析前100个文档
                        
                        if samples['documents']:
                            # 文档长度分析
                            doc_lengths = [len(doc) for doc in samples['documents']]
                            
                            col_len1, col_len2 = st.columns(2)
                            with col_len1:
                                fig_len = px.histogram(
                                    x=doc_lengths,
                                    title="文档长度分布",
                                    labels={'x': '文档长度', 'y': '数量'}
                                )
                                st.plotly_chart(fig_len, use_container_width=True)
                            
                            with col_len2:
                                stats_summary = {
                                    "平均长度": f"{sum(doc_lengths)/len(doc_lengths):.1f}",
                                    "最大长度": max(doc_lengths),
                                    "最小长度": min(doc_lengths),
                                    "中位数": sorted(doc_lengths)[len(doc_lengths)//2]
                                }
                                st.dataframe(pd.DataFrame([stats_summary]), use_container_width=True)
                            
                            # 元数据分析
                            if samples['metadatas']:
                                st.write("**元数据字段分析:**")
                                metadata_keys = set()
                                for meta in samples['metadatas']:
                                    if meta:
                                        metadata_keys.update(meta.keys())
                                
                                if metadata_keys:
                                    metadata_df = pd.DataFrame({
                                        "字段名": list(metadata_keys),
                                        "出现次数": [
                                            sum(1 for meta in samples['metadatas'] if meta and key in meta)
                                            for key in metadata_keys
                                        ]
                                    })
                                    st.dataframe(metadata_df, use_container_width=True)
                    except Exception as e:
                        st.error(f"分析失败: {str(e)}")
    except Exception as e:
        st.error(f"统计分析失败: {str(e)}")

# ==================== TAB 5: 系统信息 ====================
with tab5:
    st.header("⚙️ 系统信息")
    
    # 数据库信息
    st.subheader("数据库信息")
    
    info_col1, info_col2 = st.columns(2)
    
    with info_col1:
        st.write("**基础信息:**")
        try:
            collections = client.list_collections()
            st.success("✅ 数据库连接正常")
            st.write(f"集合数量: {len(collections)}")
            total_docs = sum(coll.count() for coll in collections)
            st.write(f"文档总数: {total_docs}")
        except Exception as e:
            st.error(f"❌ 数据库连接异常: {str(e)}")
        
        st.write(f"数据库路径: `{db_path}`")
        
        # 连接测试
        if st.button("🔄 测试连接"):
            try:
                collections = client.list_collections()
                st.success(f"✅ 连接成功！找到 {len(collections)} 个集合")
            except Exception as e:
                st.error(f"❌ 连接失败: {str(e)}")
    
    with info_col2:
        st.write("**系统状态:**")
        
        # 检查目录存在
        import os
        if os.path.exists(db_path):
            st.success("✅ 数据库目录存在")
            
            # 检查目录大小
            try:
                total_size = 0
                file_count = 0
                for dirpath, dirnames, filenames in os.walk(db_path):
                    for f in filenames:
                        fp = os.path.join(dirpath, f)
                        total_size += os.path.getsize(fp)
                        file_count += 1
                
                st.write(f"数据库大小: {total_size / (1024*1024):.2f} MB")
                st.write(f"文件数量: {file_count}")
                
                # 最近修改时间
                if file_count > 0:
                    import time
                    mod_time = os.path.getmtime(db_path)
                    st.write(f"最后修改: {time.ctime(mod_time)}")
            except:
                st.write("数据库信息: 无法获取")
        else:
            st.error("❌ 数据库目录不存在")
    
    # 操作日志
    st.subheader("📋 操作日志")
    
    if st.session_state.operation_log:
        log_df = pd.DataFrame(st.session_state.operation_log)
        
        # 搜索过滤
        log_search = st.text_input("🔍 搜索日志", placeholder="输入关键词过滤日志...")
        if log_search:
            filtered_log = log_df[
                log_df['action'].str.contains(log_search, case=False, na=False) |
                log_df['details'].str.contains(log_search, case=False, na=False)
            ]
        else:
            filtered_log = log_df
        
        st.dataframe(
            filtered_log,
            use_container_width=True,
            column_config={
                "timestamp": st.column_config.TextColumn("时间", width="medium"),
                "action": st.column_config.TextColumn("操作", width="small"),
                "details": st.column_config.TextColumn("详情", width="large")
            }
        )
        
        # 日志操作
        log_col1, log_col2, log_col3 = st.columns(3)
        with log_col1:
            if st.button("📥 导出日志"):
                log_filename = f"operation_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
                log_df.to_csv(log_filename, index=False, encoding='utf-8-sig')
                
                with open(log_filename, 'r', encoding='utf-8-sig') as f:
                    st.download_button(
                        label="下载日志CSV",
                        data=f,
                        file_name=log_filename,
                        mime="text/csv"
                    )
        
        with log_col2:
            if st.button("🗑️ 清空日志"):
                st.session_state.operation_log = []
                st.success("✅ 日志已清空")
                st.rerun()
        
        with log_col3:
            if st.button("📊 生成报告"):
                report = {
                    "生成时间": datetime.now().isoformat(),
                    "日志总数": len(log_df),
                    "操作统计": log_df['action'].value_counts().to_dict(),
                    "最新操作": log_df.iloc[-1].to_dict() if len(log_df) > 0 else None
                }
                
                st.json(report, expanded=False)
    else:
        st.info("暂无操作日志")

# 页脚
st.markdown("---")
st.caption(f"🗃️ ChromaDB向量数据库管理平台 | {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | 使用PersistentClient连接本地数据库")