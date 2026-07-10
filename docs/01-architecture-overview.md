# MammoCoPilot 架构总览 v1.0

## 项目定位

放射科医生 AI 阅片协作工作站。提供:
- **二级级联诊断**: 一级快速筛查 + 二级精细诊断
- **AI 辅助标注**: 自动标注病灶, 医生确认/修改/驳回
- **自然语言交互**: 用对话操控影像、生成报告
- **域泛化**: 跨医院/跨设备的诊断一致性

## 系统架构图

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          MammoCoPilot 工作站                             │
│                                                                         │
│  ┌──────────────────────────────┐  ┌──────────────────────────────────┐ │
│  │    OHIF Viewer (DICOM 阅片)   │  │    交互面板 (React 组件)         │ │
│  │  ┌────────────────────────┐  │  │  ┌────────────────────────────┐  │ │
│  │  │ 4-View 乳腺摄影悬挂协议  │  │  │  │ 对话窗口  │ 标注列表       │  │ │
│  │  │ L-CC  │ R-CC           │  │  │  ├──────────┼───────────────┤  │ │
│  │  │───────┼────────        │  │  │  │用户: 标记 │ A1: mass 4B ✓ │  │ │
│  │  │ L-MLO │ R-MLO          │  │  │  │ Agent:完成│ A2: calc 2  ✗ │  │ │
│  │  └────────────────────────┘  │  │  └────────────────────────────┘  │ │
│  │  工具栏: 🔍 ✏️ 📏 🔄 📋      │  │  ┌────────────────────────────┐  │ │
│  │                              │  │  │ 报告面板 (BI-RADS 模板)      │  │ │
│  └──────────────────────────────┘  │  └────────────────────────────┘  │ │
│                                    └──────────────────────────────────┘ │
│                                    │ REST API + WebSocket               │
├────────────────────────────────────┼────────────────────────────────────┤
│                          API Gateway (FastAPI)                           │
│  /studies  /diagnoses  /annotations  /chat  /reports  /ws              │
├────────────────────────────────────┼────────────────────────────────────┤
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────────────┐ │
│  │   诊断引擎        │  │   标注引擎        │  │   Agent 对话引擎         │ │
│  │                  │  │                  │  │                         │ │
│  │ Stage 1 筛查      │  │ CAM → ROI → 标注  │  │ DeepSeek V4 Flash       │ │
│  │  ├─ DFFDG 归一化  │  │ 病灶分类          │  │  ├─ Function Calling    │ │
│  │  ├─ 轻量 Backbone │  │ CRUD + 状态管理   │  │  ├─ ReAct Agent Loop    │ │
│  │  └─ 风险分级       │  │ DICOM SR/SEG 导出 │  │  └─ 8 个工具             │ │
│  │                  │  │                  │  │                         │ │
│  │ Stage 2 诊断      │  │                  │  │ RAG 知识库               │ │
│  │  ├─ LAS-GAM 网络  │  │                  │  │  ├─ ChromaDB + BGE      │ │
│  │  ├─ 三路分类       │  │                  │  │  ├─ BI-RADS/指南/规范    │ │
│  │  └─ BI-RADS 分级  │  │                  │  │  └─ Safety Guardrails    │ │
│  └────────┬─────────┘  └────────┬─────────┘  └───────────┬─────────────┘ │
│           └─────────────────────┼─────────────────────────┘              │
│                                 │                                        │
│  ┌──────────────────────────────┼──────────────────────────────────────┐ │
│  │                        数据层                                        │ │
│  │  PostgreSQL(元数据)  MinIO(图像)  Weights(.pth)  Orthanc(DICOM归档)  │ │
│  └─────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────┘
```

## 核心设计原则

### 1. 诊断与交互分离
- **诊断**: 完全由确定性 CV 模型完成 (PyTorch, 可审计, 可复现)
- **交互**: LLM 只做意图理解 + 回复格式化, 不做诊断

### 2. LLM 安全铁律 (Agent v2.2, 8 个工具)

LLM 作为 Agent 推理核心, 通过 Function Calling 调用工具获取信息, 但不能独立诊断。

```
LLM 可以:                           LLM 禁止:
✅ 调用工具获取诊断数据                ❌ 修改诊断结论
✅ 查询知识库获取 BI-RADS/指南标准     ❌ 独立判断 BI-RADS 级别
✅ 解释 CV 模型输出和依据              ❌ 建议治疗方案
✅ 格式化并增量修改报告                ❌ 质疑 CV 模型输出
✅ 动态决定调用哪些工具                ❌ 绕过安全护栏
✅ 将结构化结果翻译为医学对话           ❌ 生成自由格式诊断文本
```

### 3. 级联诊断策略
- **Stage 1 (筛查)**: 高灵敏度, 低延迟. 正常 → 终止; 可疑/紧急 → 升级
- **Stage 2 (诊断)**: 完整 LAS-GAM 分析, 包含 BI-RADS 分级

## 技术栈

| 层 | 技术 | 版本 | 状态 |
|----|------|------|------|
| **前端框架** | React + Vite + TypeScript | 18/5/5.5 | ✅ |
| **前端样式** | Tailwind CSS 4 | 4.x | ✅ |
| **前端状态** | Zustand + React Query | 4/5 | ✅ |
| **诊断模型** | PyTorch + torchvision | 2.x | ✅ |
| **域泛化** | DFFDG (自研) | v1 | ✅ |
| **API 框架** | FastAPI | 0.110+ | ✅ |
| **数据库 (dev)** | SQLite (aiosqlite) | — | ✅ |
| **数据库 (prod)** | PostgreSQL | 16 | — |
| **图像存储** | MinIO / local filesystem fallback | latest | ✅ |
| **LLM** | DeepSeek V4 Flash (外部 API) | v4-flash | — |
| **Agent 框架** | ReAct + Function Calling | — | — |
| **RAG 向量库** | ChromaDB (嵌入式) | 0.4+ | — |
| **RAG 嵌入** | BAAI/bge-large-zh-v1.5 | — | — |
| **前端状态** | Zustand + React Query + Canvas2D | 4/5 | ✅ |
| **CAM 渲染** | Canvas2D 客户端 + 服务端 PNG 回退 | — | ✅ |
| **深色模式** | CSS 自定义属性 + Tailwind v4 `.dark` 类 | — | ✅ |
| **流式对话** | SSE (Server-Sent Events) | — | ✅ |
| **演示模式** | GuidedTour + DemoBanner + demoData | — | ✅ |
| **异步** | asyncio + httpx | — | ✅ |

## 模块依赖关系

```
frontend (OHIF + React)
    │
    ▼
api_gateway (FastAPI)
    │
    ├──► engine/
    │    ├── dffdg.py          (频带归一化)
    │    ├── screen.py         (Stage 1 筛查)
    │    └── diagnosis.py      (Stage 2 诊断, 封装 LAS-GAM)
    │
    ├──► annotation/
    │    ├── generator.py      (CAM→ROI→标注)
    │    ├── manager.py        (CRUD + 状态管理)
    │    └── dicom_export.py   (DICOM SR/SEG)
    │
    └──► llm/
         ├── agent.py          (Agent 循环 — ReAct + Function Calling)
          ├── tools.py          (ToolRegistry — 8 个工具)
         ├── kb_search.py      (RAG 检索 — ChromaDB + BGE)
         ├── kb_loader.py      (知识库入库)
         ├── guardrails.py     (输入/输出护栏)
         └── prompts.py        (System Prompt 模板)
```

## 数据流: 一次完整阅片

```
1. 上传 DICOM/JPEG/PNG → 本地存储 (MinIO 不可用时) → SQLite 记录元数据
2. 触发诊断 → Stage 1 筛查 (后台异步)
   ├─ Normal → 生成阴性报告草稿 → 结束
   └─ Suspicious/Urgent → Stage 2 诊断
3. Stage 2 诊断 → CAM 热力图 (19×19 → 600×600) → 保存 heatmaps/ + masks/
   → ROI → 病灶标注 (status=proposed) → 保存 lesions_json
4. 医生审视:
   ├─ 查看 4-view 图像 + CAM 热力图 (乳房掩码裁剪)
   ├─ 查看 AI 预标注 (标注列表面板)
   ├─ 确认 (confirmed) / 驳回 (rejected) / 修改 (原 rejected, 新 modified)
   ├─ 手动绘制标注 (bbox/polygon/point)
   └─ WebSocket 实时同步标注变更
5. Agent 对话 (Phase 4):
   ├─ 医生通过对话面板与 Agent 交互
   ├─ Agent 调用工具获取病灶数据 / 查知识库 / 渲染 ROI 图
   ├─ Agent 多轮推理后给出有依据的回答
   └─ 对话记录持久化到 conversations 表
6. 报告生成 (Phase 4):
   ├─ Agent 驱动 BI-RADS 报告生成 (Markdown + 结构化 JSON)
   ├─ 医生审阅 / 编辑 / 签发
   └─ 报告持久化到 reports 表
```

## 性能目标

| 指标 | 目标值 |
|------|--------|
| Stage 1 推理延迟 | < 2s |
| Stage 2 推理延迟 | < 5s |
| LLM 意图解析延迟 | < 1s (Agent 推理, 不含工具调用) |
| Agent 端到端对话延迟 | < 3s (含工具调用, 流式首 token < 1s) |
| RAG 检索延迟 | < 500ms (ChromaDB + BGE, top-5) |
| API 响应时间 (95分位) | < 500ms |
| 并发诊断请求 | ≥ 4 |
| GPU 显存需求 | < 8GB (单卡, CV 模型 ~485MB, RAG 嵌入走 CPU)
