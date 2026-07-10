# MammoCoPilot

放射科医生 AI 阅片协作工作站 —— 基于 DFFDG 域泛化 + LAS-GAM 多视图不对称分析的乳腺癌智能诊断 Agent。

## 快速开始

```bash
git clone <repo-url>
cd ruxianai-agent
cp .env.example .env
docker-compose up -d postgres minio orthanc
pip install -r requirements.txt
cd backend && alembic upgrade head
uvicorn backend.main:app --reload
```

## 文档索引

| 文档 | 内容 |
|------|------|
| [01-架构总览](docs/01-architecture-overview.md) | 系统全景、设计原则、技术栈、模块依赖 |
| [02-API 规范](docs/02-api-specification.md) | 全部 REST + WebSocket 接口定义 |
| [03-数据库设计](docs/03-database-schema.md) | 完整 DDL、ER 关系、状态机 |
| [04-模型集成](docs/04-model-integration.md) | DFFDG + LAS-GAM 集成方案、推理管线 |
| [05-标注引擎](docs/05-annotation-engine.md) | AI 自动标注、医生交互、状态管理、DICOM 导出 |
| [06-NL 对话引擎](docs/06-nl-interaction.md) | 三层安全护栏、意图解析、命令执行、对话流程 |
| [07-开发路线图](docs/07-development-roadmap.md) | 4 阶段 18 周计划、里程碑、风险评估 |
| [08-部署指南](docs/08-deployment.md) | docker-compose、环境变量、生产检查清单 |
| [09-AutoDL+SSH 操作指南](docs/09-automation-workflow.md) | AutoDL API + ssh-skill 联合自动化工作流 |
| [10-模型训练实操指南](docs/10-model-training-guide.md) | ★ LAS-GAM + DFFDG 从零训练完整步骤 |

## 目录结构

```
ruxianai-agent/
├── backend/
│   ├── api/            # FastAPI 路由
│   ├── engine/         # 诊断引擎 (DFFDG + LAS-GAM)
│   ├── annotation/     # 标注引擎
│   ├── llm/            # 对话引擎 (HuatuoGPT-o1)
│   ├── db/             # 数据库模型 & 迁移
│   └── utils/          # 工具函数
├── frontend/
│   ├── ohif/           # OHIF Viewer (DICOM 阅片)
│   └── mammocopilot/   # 自定义 React 组件
├── models/             # 模型权重 (gitignored)
├── tests/
├── docker/
├── docs/               # 📚 全部开发文档 + 两篇论文 PDF
├── lasgam-128-6.py     # 原始 LAS-GAM 训练代码 (参考)
└── requirements.txt
```

## 核心技术

- **诊断**: PyTorch + LAS-GAM (`docs/Lesion_Asymmetry_*.pdf`, IEEE TMI 2026) + DFFDG (`docs/Dynamic frequency-band*.pdf`, MMS 2026)
- **域泛化**: 动态频带滤波 (DFFDG)
- **前端**: OHIF Viewer + Cornerstone3D (DICOM 阅片)
- **LLM**: 通义千问 API (中文医疗) — 仅做交互, 不做诊断
- **存储**: PostgreSQL + MinIO + Orthanc (DICOM 归档)
- **标注**: AI 自动标注 + 医生确认/修改 → DICOM SR/SEG 导出
