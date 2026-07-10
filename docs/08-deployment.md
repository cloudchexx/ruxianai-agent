# MammoCoPilot 部署指南 v2.0

> **当前状态**: Phase 0–2 完成。FastAPI 已部署至 AutoDL GPU 实例，health check 正常。
> 公网入口: `https://u528859-78351e099688.westd.seetacloud.com:8443`

## 当前运行环境 (AutoDL)

| 项目 | 值 |
|------|-----|
| 实例 UUID | `pro-78351e099688` |
| SSH 别名 | `mammo-new` (port 51606) |
| GPU | NVIDIA GeForce RTX 4080 SUPER, 32GB VRAM |
| CPU RAM | 62 GB |
| 镜像 | `base-image-l2t43iu6uk` (PyTorch 2.0, CUDA 11.8) |
| Python | 3.8 (`/root/miniconda3/bin/python`) |
| 数据库 | SQLite in-memory (dev) — 待升级 PostgreSQL |
| 代理映射 | `127.0.0.1:6006` → `https://u528859-78351e099688.westd.seetacloud.com:8443` |
| 单价 | ¥1.68/小时 |
| 数据盘 | `/root/autodl-tmp/` (关机保留) |

### 服务端快速启动

```bash
# SSH 登录后
cd /root/autodl-tmp/work
export DATABASE_URL=sqlite+aiosqlite://
export SECRET_KEY=test-secret
export PYTHONPATH=/root/autodl-tmp/work
nohup /root/miniconda3/bin/python run_server.py > /tmp/server.log 2>&1 &
```

### 服务端目录结构

```
/root/autodl-tmp/
├── data/
│   └── ddsm_gray_600/                  # 训练/测试数据 (1287 patients)
│       ├── benign/                      # 623 例
│       └── malignant/                   # 664 例
└── work/
    ├── backend/                         # FastAPI 应用 (Phase 1-2)
    │   ├── main.py                      # 应用入口 + lifespan
    │   ├── api/v1/endpoints/            # health, studies, images, diagnosis
    │   ├── engine/                      # lasgam, dffdg, diagnosis, birads, cam_roi
    │   ├── services/                    # dicom_parser, storage, study_service
    │   ├── models/                      # SQLAlchemy ORM (9 tables)
    │   ├── schemas/                     # Pydantic v2 (8 modules)
    │   ├── annotation/                  # generator
    │   └── db/                          # session, migrations
    ├── engine/                          # 原始模型代码
    │   ├── dffdg.py                     # DFFDG model (DFFM + FFM)
    │   └── lasgam-128-6.py              # LAS-GAM model (GMIC)
    ├── checkpoints/
    │   ├── dffdg_best.pth               # DFFDG 权重 (70 MB)
    │   └── lasgam_best.pth              # LAS-GAM 权重 (415 MB)
    ├── joint_inference.py               # 联合推理脚本
    ├── run_server.py                    # 服务启动脚本
    └── output/                          # 推理产出 (CAM + ROI)
```

### Python 3.8 兼容性注意事项

AutoDL 基础镜像使用 **Python 3.8**，需注意：
- `X | None` union 语法不支持 → 使用 `Optional[X]`
- `list[X]`, `dict[K,V]` 不支持 → 使用 `List[X]`, `Dict[K,V]`
- `typing.Annotated` 不支持 → 使用 `typing_extensions.Annotated`
- 安装 `eval_type_backport` 用于 Pydantic/SQLAlchemy runtime 类型评估
- 所有文件必须有 `from __future__ import annotations`

## 环境要求

| 组件 | 最低 | 推荐 |
|------|------|------|
| OS | Ubuntu 20.04 / Windows 10+ | Ubuntu 22.04 |
| Python | 3.10 | 3.11 |
| CUDA | 11.8 | 12.1 |
| GPU VRAM | 8 GB | 16 GB+ |
| RAM | 16 GB | 32 GB |
| 磁盘 | 50 GB (不含图像数据) | 200 GB+ |

---

## 1. 开发环境 (docker-compose)

```bash
# 1. 克隆仓库
git clone <repo-url> ruxianai-agent
cd ruxianai-agent

# 2. 复制环境变量
cp .env.example .env
# 编辑 .env, 设置数据库密码等

# 3. 安装 Python 依赖
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 4. 启动基础设施
docker-compose up -d postgres minio orthanc

# 5. 运行数据库迁移
cd backend
alembic upgrade head

# 6. 下载模型权重
# 将训练好的 .pth 文件放入 models/checkpoints/
# 或从远程下载:
# python scripts/download_weights.py

# 7. 启动 API 服务
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000

# 8. 启动前端 (开发模式)
cd frontend/ohif
yarn install
yarn run dev
```

---

## 2. docker-compose.yml

```yaml
version: '3.8'

services:
  # ---- API 服务 ----
  api:
    build:
      context: .
      dockerfile: docker/Dockerfile.api
    ports:
      - "8000:8000"
    environment:
      - DATABASE_URL=postgresql://mammo:mammo@postgres:5432/mammocopilot
      - MINIO_ENDPOINT=minio:9000
      - ORTHANC_URL=http://orthanc:8042
      - CUDA_VISIBLE_DEVICES=0
    volumes:
      - ./models:/app/models:ro
    depends_on:
      - postgres
      - minio
      - orthanc
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]

  # ---- PostgreSQL ----
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: mammo
      POSTGRES_PASSWORD: mammo
      POSTGRES_DB: mammocopilot
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U mammo"]
      interval: 5s
      timeout: 5s
      retries: 5

  # ---- MinIO (S3 兼容对象存储) ----
  minio:
    image: minio/minio:latest
    command: server /data --console-address ":9001"
    environment:
      MINIO_ROOT_USER: minioadmin
      MINIO_ROOT_PASSWORD: minioadmin
    ports:
      - "9000:9000"   # API
      - "9001:9001"   # Console
    volumes:
      - minio_data:/data
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9000/minio/health/live"]
      interval: 10s
      timeout: 5s
      retries: 3

  # ---- Orthanc (DICOM 归档) ----
  orthanc:
    image: orthancteam/orthanc:latest
    ports:
      - "8042:8042"   # HTTP API
      - "4242:4242"   # DICOM
    environment:
      ORTHANC__NAME: MammoCoPilot
      ORTHANC__DICOM_WEB__ENABLED: "true"
      ORTHANC__POSTGRESQL__ENABLED: "false"
    volumes:
      - orthanc_data:/var/lib/orthanc/db
      - ./docker/orthanc.json:/etc/orthanc/orthanc.json:ro

  # ---- Redis (WebSocket + 缓存) ----
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

  # ---- LLM 推理服务 (可选, 独立部署) ----
  llm:
    build:
      context: .
      dockerfile: docker/Dockerfile.llm
    ports:
      - "8080:8080"
    environment:
      - MODEL_NAME=huatuogpt-o1-7b
    volumes:
      - ./models/llm:/app/models:ro
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]

volumes:
  postgres_data:
  minio_data:
  orthanc_data:
```

---

## 3. 环境变量 (.env)

```bash
# 数据库
DATABASE_URL=postgresql+asyncpg://mammo:mammo@localhost:5432/mammocopilot

# MinIO
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin
MINIO_BUCKET=dicom-images
MINIO_SECURE=false

# Orthanc DICOM
ORTHANC_URL=http://localhost:8042
ORTHANC_USERNAME=orthanc
ORTHANC_PASSWORD=orthanc

# LLM
LLM_ENDPOINT=http://localhost:8080/v1
LLM_MODEL=huatuogpt-o1-7b
LLM_TEMPERATURE=0.0

# 模型
MODEL_CHECKPOINT_DIR=models/checkpoints
LASGAM_CHECKPOINT=models/checkpoints/lasgam/fold_1_epoch_40.pth
DFFDG_CHECKPOINT=models/checkpoints/dffdg/dffdg_v1.pth

# GPU
CUDA_VISIBLE_DEVICES=0

# 安全
JWT_SECRET_KEY=change-me-in-production
CORS_ORIGINS=http://localhost:3000

# 日志
LOG_LEVEL=INFO
```

---

## 4. LLM 独立部署

```dockerfile
# docker/Dockerfile.llm
FROM nvidia/cuda:12.1-runtime-ubuntu22.04

RUN apt-get update && apt-get install -y python3.11 python3-pip
RUN pip install vllm fastapi uvicorn

COPY backend/llm/ /app/
COPY models/llm/ /app/models/

WORKDIR /app

EXPOSE 8080

CMD ["python", "-m", "vllm.entrypoints.openai.api_server",
     "--model", "/app/models/huatuogpt-o1-7b",
     "--host", "0.0.0.0",
     "--port", "8080",
     "--max-model-len", "4096"]
```

或者使用 Ollama (更轻量):
```bash
# 安装 Ollama
curl -fsSL https://ollama.com/install.sh | sh

# 拉取模型 (如果支持)
ollama pull huatuogpt-o1:7b

# 或使用 Qwen2.5 作为基础
ollama pull qwen2.5:7b
```

---

## 5. 生产部署检查清单

### 安全
- [ ] 所有默认密码已更改
- [ ] JWT_SECRET_KEY 已设置唯一值
- [ ] CORS 仅允许白名单域名
- [ ] API 启用 HTTPS (nginx 反向代理)
- [ ] 数据库端口不对外暴露
- [ ] MinIO 启用 TLS

### 性能
- [ ] PostgreSQL 连接池配置 (≥20)
- [ ] 模型推理使用 GPU
- [ ] 静态文件 CDN (如有外网访问)
- [ ] Redis 缓存热数据
- [ ] API 限流 (防止滥用)

### 监控
- [ ] 健康检查端点: `GET /health`
- [ ] GPU 监控 (nvidia-smi)
- [ ] 日志收集 (ELK/Loki)
- [ ] 告警规则 (磁盘/内存/GPU)

### 备份
- [ ] PostgreSQL 每日备份
- [ ] MinIO 数据备份 (或版本控制)
- [ ] 模型权重备份到独立存储

---

## 6. nginx 反向代理 (生产)

```nginx
server {
    listen 443 ssl;
    server_name mammocopilot.example.com;

    ssl_certificate /etc/ssl/certs/mammocopilot.crt;
    ssl_certificate_key /etc/ssl/private/mammocopilot.key;

    # API
    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        client_max_body_size 500M;  # DICOM 文件较大
    }

    # WebSocket
    location /ws/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }

    # OHIF Viewer
    location / {
        proxy_pass http://127.0.0.1:3000;
    }
}
```

---

## 7. 常见问题

### Q: GPU 内存不足
降低 batch_size 或使用 FP16:
```python
model = model.half()  # FP16
```

### Q: DICOM 文件解析失败
确认 pydicom 版本 ≥ 2.4, 支持所有 transfer syntax:
```bash
pip install pydicom>=2.4 python-gdcm
```

### Q: OHIF 无法加载图像
检查 Orthanc DICOMweb 端点: `http://orthanc:8042/dicom-web/studies`
确认 CORS 配置允许 OHIF 的域名。

### Q: LLM 推理慢
- 使用 vLLM 替代原生 transformers
- 减小 max-model-len
- 考虑使用 API 服务 (通义千问) 替代本地部署

---

## 8. 数据目录结构 (宿主机)

```
/data/mammocopilot/
├── postgres/          # PostgreSQL 数据
├── minio/             # MinIO 对象存储
│   └── dicom-images/  # DICOM 文件
├── orthanc/           # Orthanc DICOM 数据库
├── models/            # 模型权重 (只读)
│   ├── dffdg/
│   ├── lasgam/
│   └── llm/
├── logs/              # 应用日志
└── backups/           # 数据库 + MinIO 备份
```
