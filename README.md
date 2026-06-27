# 金融智能问数（Finance Query Agent）

基于 LangGraph 的金融领域 **自然语言问数** 系统：用户用中文提问，Agent 检索元数据、生成 SQL、执行查询并返回结构化结果。配套 Vue 对话前端，适合演示与答辩场景。

## 功能概览

- **NL2SQL**：模板匹配 + LLM 生成，经校验后只读执行
- **元数据检索**：MySQL meta 库 + Qdrant 向量 + Elasticsearch 全文
- **流式响应**：SSE 推送 Agent 四阶段进度与最终结果
- **前端对话**：SQL 展示与复制、指标卡片、常用问法、空结果/截断提示

## 技术栈

| 层级 | 技术 |
| --- | --- |
| 后端 | Python 3.12 · FastAPI · LangGraph · SQLAlchemy |
| 数据 | MySQL（业务库 + meta 库）· Qdrant · Elasticsearch |
| 模型 | Embedding（BGE）· DeepSeek 等 OpenAI 兼容 API |
| 前端 | Vue 3 · Vite 7 |

## 架构（简图）

```
用户 → Vue 前端 → POST /api/query (SSE)
                      ↓
              LangGraph Agent（12 节点）
         意图识别 → 元数据检索 → SQL 生成/校验 → 执行 → 格式化
                      ↓
              MySQL finance 库（只读查询）
```

## 快速开始

### 1. 环境准备

- Python 3.12+，[uv](https://docs.astral.sh/uv/) 包管理
- MySQL、Qdrant、Elasticsearch、Embedding 服务（见 `.env.example`）
- 问数前端另需 Node.js 20+

### 2. 后端

```powershell
cp .env.example .env   # 按实际环境填写
uv sync
uv run -m app.main     # 默认 http://127.0.0.1:8000
```

健康检查：`GET /health`

### 3. 前端（可选）

```powershell
cd frontend
npm install
npm run dev            # 通常 http://127.0.0.1:5173
```

开发模式下 `/api` 由 Vite 代理到后端 8000 端口。更多说明见 [frontend/README.md](frontend/README.md)。

### 4. 命令行试问

```powershell
uv run python -m app.scripts.demo_query_api "本月新增客户数是多少"
```

## 主要 API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/api/query` | 自然语言问数（SSE 流式） |
| `GET` | `/health` | 服务健康检查 |

请求体示例：

```json
{ "question": "查询本月新增客户数" }
```

## 目录结构

```
app/           问数 Agent、API、元数据与 SQL 服务
conf/          meta_config.yaml 等配置
frontend/      Vue 对话界面
scripts/       造数与验收脚本（可选）
```

## 说明

- 本仓库 README 仅保留 **项目概览与上手步骤**，便于 GitHub 首页阅读。
- 完整 **业务数据字典、造数规则与 REST 接口定义** 在本地 `docs/业务数据与接口全量说明.md`（约 7500 行，不随仓库公开推送）。
- 面试/答辩复习材料、架构与部署细节等同理放在 `docs/` 目录本地维护。

## License

Private / 学习演示用途，按需自行补充开源协议。
