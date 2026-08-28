# 翱翔书库

面向西北工业大学学生的二手教材交易平台。按院系/年级/课程号/课程名/教材名精准找书，站内留言，线下面交自取。

- 项目规划与开发约定：见 [AGENTS.md](AGENTS.md)（**动手前必读**）
- 技术栈：FastAPI + PostgreSQL + Redis | Vue 3 + Element Plus
- Python 环境：conda 虚拟环境 `aoxiang`（`backend/environment.yml`）

## 快速开始

```bash
# 1. 创建并激活环境
conda env create -f backend/environment.yml
conda activate aoxiang

# 2. 配置环境变量
cp backend/.env.example backend/.env   # 填入数据库/SMTP 等配置

# 3. 数据库迁移 + 启动后端
cd backend && alembic upgrade head
uvicorn app.main:app --reload --port 8000

# 4. 前端
cd frontend && npm install && npm run dev
```

> 尚未实现的步骤以 AGENTS.md 路线图为准。

## 环境镜像源（本机网络实测）

- conda：defaults 官方源易断连，`environment.yml` 使用中科大 conda-forge 镜像。
- pip：清华源不可用，改用阿里云 `https://mirrors.aliyun.com/pypi/simple`：
  ```bash
  conda run -n aoxiang pip install <包名> -i https://mirrors.aliyun.com/pypi/simple
  ```
