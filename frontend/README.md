# 翱翔书库 · 前端

Vue 3 + Vite + TypeScript + Element Plus + Pinia + Vue Router。

## 启动（开发）

```bash
cd frontend
npm install        # 依赖已配 npmmirror 镜像（.npmrc）
npm run dev        # http://localhost:5173
```

开发服务器把 `/api` 与 `/uploads` 代理到 `http://127.0.0.1:8000`，需先启动后端：

```bash
cd backend && conda run -n aoxiang uvicorn app.main:app --reload --port 8000
```

## 常用命令

| 命令 | 说明 |
|---|---|
| `npm run dev` | 开发服务器（5173，代理后端） |
| `npm run build` | vue-tsc 类型检查 + 产物构建 |
| `npm run typecheck` | 仅类型检查 |

## 结构约定

- `src/api/`：接口层，`client.ts` 统一注入 Bearer、401 自动用 refresh_token 续期并重放、错误信封转 `ApiError`。
- `src/types/api.ts`：与后端 Pydantic Schema 一一对应的类型，接口变更时同步维护。
- `src/views/`：页面；`src/components/`：跨页复用组件（商品卡片、照片管理）。
- 价格一律以分存储（`price_fen`），仅 `utils/format.ts` 负责分↔元转换展示。

## 开发环境提示

- 未配置 SMTP 时，注册/重发验证码的响应带 `dev_code`，页面会以黄色提示条显示，便于无邮箱联调。
- 登录态存 localStorage（access + refresh），401 时自动续期；refresh 失效则回登录页。
