# 翱翔书库

面向西北工业大学学生的二手教材交易平台。按院系/年级/课程号/课程名/教材名精准找书，站内留言，线下面交自取。

- **接手必读**：[AGENTS.md](AGENTS.md)（架构原则与开发约定）、[HANDOFF.md](HANDOFF.md)（现状与命令速查）
- 每轮落地记录：[联调变更台账.md](联调变更台账.md)
- 技术栈：FastAPI + SQLAlchemy(async) + Alembic + SQLite(开发期)/PostgreSQL | Vue 3 + Element Plus（未开始）
- Python 环境：conda 虚拟环境 `aoxiang`（`backend/environment.yml`）

## 快速开始（后端）

```bash
# 1. 创建环境（conda 走中科大源，已写入 environment.yml）
conda env create -f backend/environment.yml

# 2. 建库（开发期 SQLite，无需装 PostgreSQL）
cd backend
conda run -n aoxiang alembic upgrade head

# 3. 院系种子（21 个，名单需官方校对）
conda run -n aoxiang python -m app.cli seed-colleges

# 4. 启动 + API 文档
conda run -n aoxiang uvicorn app.main:app --reload --port 8000
#    http://127.0.0.1:8000/docs

# 5. 测试与冒烟
conda run -n aoxiang python -m pytest tests -q
conda run -n aoxiang python ../scripts/smoke_test.py   # 需服务已启动
```

> 开发环境无 SMTP/Redis 依赖：验证码经 dev_echo 通道回显在注册响应的 `dev_code` 字段；限流用内存后端。生产切换见 AGENTS.md §5/§9。

## 环境镜像源（本机网络实测）

- conda：defaults 官方源易断连，`environment.yml` 使用中科大 conda-forge 镜像。
- pip：清华源不可用，改用阿里云 `https://mirrors.aliyun.com/pypi/simple`：
  ```bash
  conda run -n aoxiang pip install <包名> -i https://mirrors.aliyun.com/pypi/simple
  ```
