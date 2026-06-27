# 智能问数前端

面向金融场景的自然语言问数对话界面，含 **SQL 展示**、**常用问法** 与流式进度展示。

## 前置条件

1. 后端已启动：`uv run -m app.main`（默认 `http://127.0.0.1:8000`）
2. Node.js（建议 v20+）

## 启动

```powershell
cd frontend
npm install
npm run dev
```

浏览器访问 Vite 输出的地址（通常 `http://127.0.0.1:5173`）。

开发模式下 `/api/query` 会通过 Vite 代理转发到 `127.0.0.1:8000`。

## 功能

- SSE 流式展示 Agent 四阶段进度（可折叠）
- 展示生成 SQL，支持一键复制
- 单值指标卡片 / 多行表格展示查询结果
- 空结果与结果截断提示
- 5 条金融场景常用问题（欢迎区 + 底部快捷条）

## 构建静态资源（可选）

```powershell
npm run build
npm run preview
```

生产部署可将 `dist/` 挂到 Nginx，并配置 `/api` 反向代理到问数后端。
