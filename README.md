# 知识库

这是 polareer 的知识库项目，包含知识预处理、问答数据构建、检索增强和 Web 问答界面。

## 项目结构

- `knowledge_preprocess/`：知识文档切分、清洗和问答数据生成脚本。
- `knowledge_rag/`：向量库构建、检索调试和数据诊断脚本。
- `knowledge_web/`：前后端 Web 应用。
  - `backend/`：FastAPI 后端服务。
  - `frontend/`：静态前端页面。

## 后端运行

```powershell
cd knowledge_web/backend
pip install -r requirements.txt
uvicorn main:app --reload
```

## 前端运行

```powershell
cd knowledge_web/frontend
python server.py
```

## 数据与索引

向量数据库、Whoosh 索引、运行日志、缓存文件和本地虚拟环境属于运行时生成内容，默认不提交到 GitHub。需要部署或复现时，请在本地重新生成这些数据。

## 作者

- GitHub：polareer
