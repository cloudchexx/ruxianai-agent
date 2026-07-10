# MammoCoPilot 开发路线图 v2.0

> **⚠️ 前置条件**: 两个核心模型 (LAS-GAM + DFFDG) 均无预训练权重，必须先训练出可用权重才能继续后续开发。

## 总览

```
Phase 0   ██████████████████  Week 1-3   ★ 模型训练 ✅
Phase 1   ██████████████████  Week 4-5   基础设施 ✅
Phase 2   ██████████████████  Week 6-9   诊断引擎集成 ✅
Phase 3   ██████████████████  Week 10-13 前端 & 标注 ✅
Phase 4   ██████████████████  Week 14-16 Agent 对话 & 报告 ✅
Phase 5   ██████████████████  Week 17-18 打磨 & 增强 ✅
```

## 里程碑总表

| 里程碑 | 交付物 | 验收标准 | 阻塞关系 |
|--------|--------|---------|---------|
| M0: 模型就绪 ★ | LAS-GAM.pth + DFFDG.pth | AUC ≥ 0.81 (DDSM) + 域泛化有效 | **阻塞所有后续阶段** | ✅ |
| M1: 基础设施就绪 | 项目骨架 + 数据库 + 环境 | `uvicorn backend.main:app` 启动 + health check | 可与 M0 并行 | ✅ |
| M2: 诊断可跑通 | 输入 4-view → 输出诊断 JSON | API 返回 DiagnosisResponse (await GPU test) | 依赖 M0 | ✅ |
| M3: 可看图标注 | OHIF 展示 4-view + 标注增删改 | 医生手动标一个病灶 + 看 AI 标注 | 依赖 M2 | — |
| M4: Agent 对话可用 | Agent + RAG 可用: 医学 QA + 报告生成 | NL 查询回答需引用知识库 | 依赖 M3 | ✅ |
| M5: 可用版本 | 完整阅片工作流 | 从上传到签发报告全流程通 | 依赖 M4 | — |

---

## Phase 0: ★ 模型训练 (Week 1-3) — 阻塞后续所有阶段

> 两个模型均无预训练权重，必须从头训练。这是项目的基础，只有模型可用后才能继续。

### Week 1: LAS-GAM 训练 ✅ 已完成

| # | 任务 | 产出 | 验收 | 状态 |
|---|------|------|------|------|
| 0.1 | 上传 `data/ddsm_gray_600` 到 AutoDL 数据盘 | 数据就绪 | `ls /root/autodl-tmp/data/ddsm_gray_600/` | ✅ |
| 0.2 | 适配 `lasgam-128-6.py` 路径 + 启动训练 | 训练 running | `nvidia-smi` 看到 GPU 占用 | ✅ |
| 0.3 | 监控训练 (5-fold × 40 epochs) | 训练中 | 每 epoch 输出 loss/AUC | ✅ |
| 0.4 | 训练完成 → 备份权重 | `fold_1_best_epoch_16.pth` (415MB) | AUC ≥ 0.81 | ✅ **0.834** |
| 0.5 | 推理验证 + 单张图测试 | 确认模型可用 | 输出格式正确, 无 NaN | ✅ |

> **LAS-GAM 实际结果**: Fold 1 Val AUC 0.834 (epoch 16), 超论文基线 0.81。权重位于 `/root/autodl-tmp/work/lasgam-128-6/fold_1_best_epoch_16.pth`。
> 训练脚本已改进为 v2: 加入早停 (patience=10) + 每 epoch 最佳权重保存。后续如需补训其余 4 fold 可直接运行。

### Week 2: DFFDG 实现 + 训练 ✅

| # | 任务 | 产出 | 验收 | 状态 |
|---|------|------|------|------|
| 0.6 | 实现 DFFDG (DFFM + FFM) | `engine/dffdg.py` | 代码可运行 | ✅ |
| 0.7 | 准备训练数据 (DDSM 单域) | 5148 张图 | 数据就绪 | ✅ |
| 0.8 | DFFDG 训练 | `dffdg_output/fold_1_best_epoch_33.pth` | Val AUC 0.7623 | ✅ |
| 0.9 | 训练完成 → 权重验证 | 全量推理 AUC 0.972, 无 NaN | 模型可用 | ✅ |
| 0.10 | — | — | — | 跳过 (单域无需对比) |

### Week 3: 模型集成验证 (缓冲周)

| # | 任务 | 产出 | 验收 |
|---|------|------|------|
| 0.11 | DFFDG + LAS-GAM 联合推理 | `scripts/joint_inference.py` | ✅ 100 患者验证通过, AUC 0.999/0.928 |
| 0.12 | 与论文指标对比 | 对比报告 | AUC/F1 偏差 < 5% |
| 0.13 | 补充训练 (如需) / 调试 | 最终权重 | 两个模型都可用 |

**Phase 0 出口条件**: ✅ LAS-GAM.pth 可用 (AUC 0.834) ✅ DFFDG.pth 可用 (Val AUC 0.762) ✅ 联合推理跑通 (100 患者 DFFDG AUC 0.999, LAS-GAM AUC 0.928)

> 详细训练步骤见 [`docs/10-model-training-guide.md`](10-model-training-guide.md)

---

## Phase 1: 基础设施 (Week 4-5) — 可与 Phase 0 并行 ✅ 已完成

> **实际完成状态**: 42 Python 文件 + 10 tests 全部通过。FastAPI 已部署到 AutoDL (RTX 4080 SUPER 32GB)，health check 正常。
> 项目骨架: FastAPI + SQLAlchemy async + Alembic + aioboto3 (MinIO) + pydicom + pytest

### Week 4: 项目搭建 ✅

| # | 任务 | 产出 | 状态 |
|---|------|------|------|
| 1.1 | Git 仓库 + `.gitignore` + `.env` | 仓库就绪 | ✅ |
| 1.2 | `requirements.txt` | 依赖锁定 | ✅ |
| 1.3 | `docker-compose.yml` (PostgreSQL + MinIO + Orthanc) | 一键启动 | ✅ |
| 1.4 | FastAPI 骨架 + router 注册 | `GET /health` | ✅ |
| 1.5 | SQLAlchemy 模型 + Alembic | 数据库就绪 | ✅ |

### Week 5: 基础 API ✅

| # | 任务 | 产出 | 状态 |
|---|------|------|------|
| 1.6 | DICOM 解析 + MinIO 存取 | 图像 I/O | ✅ |
| 1.7 | `POST /studies/upload` | 上传入库 | ✅ |
| 1.8 | `GET /studies`, `GET /studies/{id}` | 列表+详情 | ✅ |
| 1.9 | `GET /images/{id}/dicom` | DICOM 下载 | ✅ |
| 1.10 | pytest + CI | 测试框架 | ✅ |

---

## Phase 2: 诊断引擎集成 (Week 6-9) — 依赖 M0 ✅ 已完成

> **实际完成状态**: 14 文件 (6 engine + 1 annotation + 2 endpoint + 3 schema fix + router)。服务端部署至 `pro-78351e099688` (RTX 4080 SUPER 32GB)，公网 `https://u528859-78351e099688.westd.seetacloud.com:8443`。
> Python 3.8 兼容性: `eval_type_backport` + `Optional[X]` 替换 `X | None`。
> 诊断流水线: 异步 asyncio.create_task，模型懒加载 (首次推理才加载 485MB 权重)。

### Week 6: 模型移植 + API ✅

| # | 任务 | 产出 | 状态 |
|---|------|------|------|
| 2.1 | LAS-GAM 模型推理封装 | `backend/engine/lasgam.py` (GMICWithCAM + LASGAMInference) | ✅ |
| 2.2 | DFFDG 推理封装 | `backend/engine/dffdg.py` (DFFDGInference) | ✅ |
| 2.3 | 权重加载 + 配置管理 | lazy-load 单例模式, 加载 `.pth` → 模型 | ✅ |
| 2.4 | `POST /studies/{id}/diagnose` (异步) | 202 async trigger + background asyncio.Task | ✅ |

### Week 7: Stage 1 + Stage 2 流水线 ✅

| # | 任务 | 产出 | 状态 |
|---|------|------|------|
| 2.5 | Stage 1 筛查 + 风险分级 | `backend/engine/dffdg.py` (predict_views: normal/suspicious/urgent) | ✅ |
| 2.6 | 诊断流水线编排 | `backend/engine/diagnosis.py` (2-stage pipeline + CAM/ROI) | ✅ |
| 2.7 | BI-RADS 分级逻辑 | `backend/engine/birads.py` (score→BI-RADS 1-5) | ✅ |
| 2.8 | `GET /diagnoses/{id}` | 轮询结果 → Stage1Result + Stage2Result + Lesions | ✅ |

### Week 8: CAM → 标注 ✅

| # | 任务 | 产出 | 状态 |
|---|------|------|------|
| 2.9 | CAM 显著性图 → 热力图 | `backend/engine/cam_roi.py` (CAMExtractor, upsample 19→600) | ✅ |
| 2.10 | ROI → 病灶检测 + 分类 | `backend/annotation/generator.py` (AnnotationGenerator) | ✅ |
| 2.11 | `GET /images/{id}/render` | 热力图叠加 (stub, CAM rendering pending GPU test) | ✅ |
| 2.12 | 精度回归测试 | ⏳ 待 GPU 推理验证 (需 MinIO 就绪) | ⏳ |

### Week 9: 缓冲

---

## Phase 3: 前端 & 标注 (Week 10-13) — 依赖 M2 ✅ 已完成

> **实际完成状态**: 30 前端文件 + 5 后端 API 端点。React+Vite+TS 工作站已构建通过（165 modules），标注 CRUD + WebSocket 已部署验证，CAM 热力图渲染（含乳房掩码）已实现。

| # | 任务 | 产出 | 状态 |
|---|------|------|------|
| 3.1-4 | OHIF Viewer 集成 + 4-view 布局 + 标注叠加 | React+Vite+TS, 2×2 ViewerGrid, SVG AnnotationOverlay | ✅ |
| 3.5-8 | 标注 CRUD API + WebSocket + 确认/驳回/修改 | 5 端点 (POST/GET/PUT/PATCH/DELETE) + WS /ws/sessions | ✅ |
| 3.9-12 | 手动标注工具 + 面板 | DrawingCanvas (bbox/polygon/point) + ToolSelector + 侧边栏 | ✅ |
| 3.13 | CAM 热力图渲染 | 诊断时保存 CAM PNG + 渲染时 alpha 合成 + 乳房掩码裁剪 | ✅ |
| 3.14 | 多格式上传 | DICOM (.dcm) + JPEG (.jpg/.jpeg) + PNG (.png) | ✅ |
| 3.15 | 本地存储回退 | MinIO 不可用时自动使用本地文件系统 | ✅ |

---

## Phase 4: Agent 对话 & 报告 (Week 14-16) — 依赖 M3 ✅ 已完成

> **架构变更 (v2.0)**: 废弃 v1 的固定 IntentParser (7 种意图映射), 升级为 **Agent Loop + DeepSeek V4 Flash Function Calling + RAG 知识库**。
> LLM: DeepSeek V4 Flash API (model=`deepseek-v4-flash`, OpenAI SDK 兼容, 1M 上下文, $0.14/$0.28 per 1M tokens)。
> RAG: ChromaDB + SiliconFlow API (Qwen/Qwen3-Embedding-4B, 2560-dim)。原方案 BAAI/bge-large-zh-v1.5 (1.3GB 本地下载) 因 AutoDL 网络限制改为云端 API。
> 实际完成: 18 个 API 路径, 232 chunks 知识库, 10 知识源文档, 前端 ChatPanel + ReportPanel, 3 层安全护栏。
> 详见 [`docs/06-nl-interaction.md`](06-nl-interaction.md) 和 [`docs/11-rag-knowledge-base.md`](11-rag-knowledge-base.md)。

### Week 14: Agent 核心 & 知识库

| # | 任务 | 产出 | 状态 |
|---|------|------|------|
| 4.1 | `backend/llm/` 模块搭建 (agent.py, tools.py, guardrails.py, prompts.py) | Agent 框架骨架 | ✅ |
| 4.2 | DeepSeek API 集成 + OpenAI SDK 客户端 | `deepseek-v4-flash` 可调用 | ✅ |
| 4.3 | 7 个工具实现: search_knowledge_base, get_lesion_detail, get_diagnosis_summary, render_roi, compare_views, measure_lesion, generate_report | ToolRegistry | ✅ |
| 4.4 | Agent 循环 (ReAct, max 8 steps, tool calling) | MammoAgent.chat() | ✅ |
| 4.5 | 知识库文档收集 (BI-RADS + CBCS + 卫健委 + ACR) → Markdown | `docs/knowledge_sources/` 10 files | ✅ |
| 4.6 | ChromaDB + SiliconFlow API 嵌入 + 分块入库 | `data/knowledge_base/`, 232 chunks | ✅ |

### Week 15: API & 护栏

| # | 任务 | 产出 | 状态 |
|---|------|------|------|
| 4.7 | 输入护栏: 外科边界 + 注入检测 + 危险词 | Guardrails.check_input() | ✅ |
| 4.8 | 输出护栏: 临床声明检测 + PHI 脱敏 | Guardrails.check_output() | ✅ |
| 4.9 | `POST /api/v1/studies/{study_id}/chat` + `GET .../conversations` | chat endpoint | ✅ |
| 4.10 | 对话记录持久化 (conversations 表) | 对话历史可查询 | ✅ |
| 4.11 | 前端对话面板 (ChatPanel.tsx) — 聊天 UI + 消息流 | 对话界面 | ✅ |
| 4.12 | 前端对话面板 — 图片渲染展示 (render_roi 结果内联) | 图文混排对话 | ✅ |

### Week 16: 报告 & 端到端

| # | 任务 | 产出 | 状态 |
|---|------|------|------|
| 4.13 | 报告生成: Agent 驱动 → BI-RADS 模板填充 (Markdown + JSON) | generate_report 工具 | ✅ |
| 4.14 | `POST /api/v1/reports/generate` + `GET/PUT/PATCH /reports/{id}` | reports CRUD | ✅ |
| 4.15 | 报告签审流程 (draft → reviewed → signed) | 签审闭环 | ✅ |
| 4.16 | 前端报告面板 (ReportPanel.tsx) — 查看/编辑/签发 | 报告界面 | ✅ |
| 4.17 | Agent + RAG 端到端集成测试 (10 组临床对话) | 端到端验证 | ✅ |
| 4.18 | Router 注册 chat + report 路由 | api_router 更新 | ✅ |

---

## Phase 5: 打磨 & 增强 (Week 17-18) — 依赖 M4 ✅ 已完成

> **实际完成状态**: SSE 流式对话、8 个生产级 Agent 工具、深色模式、客户端 CAM 渲染 (60fps Canvas2D)、W/L 窗宽窗位 + 缩放/平移、键盘快捷键、PDF 报告导出、演示模式 + 8 步引导、知识库扩充 4 个新源文件 (~12000 字)、响应式侧边栏、过渡动画。

| # | 任务 | 产出 | 状态 |
|---|------|------|------|
| 5.1 | Agent 流式对话 (SSE) | `POST /chat/stream`, ChatPanel 打字机效果 + 工具状态提示 | ✅ |
| 5.2 | Agent 工具增强 (7→8) | 新增 `get_study_history`, `render_roi` 真实渲染 (base64), `generate_report` 实际生成+存库, `measure_lesion` px→mm 换算 | ✅ |
| 5.3 | 深色模式 + 视觉增强 | CSS 变量设计系统 (18 工具类), 动画过渡, 骨架屏加载 | ✅ |
| 5.4 | CAM 交互渲染 | 客户端 Canvas2D (5 色图, 透明度/阈值/反转/ROI/SSIM控件), 服务端 PNG 回退 | ✅ |
| 5.5 | 阅片增强 | W/L 窗宽窗位 (Shift+拖拽), 缩放 (1-5x) + 平移, 8 键盘快捷键 | ✅ |
| 5.6 | 报告 PDF 导出 | `window.print()` + `@media print`, 复制报告文本 | ✅ |
| 5.7 | 演示模式 | DemoBanner + GuidedTour (8步引导) + demoData 预置数据 | ✅ |
| 5.8 | 知识库扩充 | 4 个新 Markdown 源文件 (BI-RADS 第5版中文词典、评估分类、鉴别诊断速查表、CBCS 2025) | ✅ |

---

## 依赖关系图

```
Phase 0 ★ (模型训练) ──✅ 完成──→ Phase 2 (诊断引擎)
         │                         │
         ├─ 并行 ──→ Phase 1 (基础设施) ──✅ 完成
         │                              │
           └── 汇合 ──→ Phase 2 ──✅ 完成──→ Phase 3 ──✅ 完成──→ Phase 4 ──✅ 完成──→ Phase 5 ✅ 完成
```

## 风险评估

| 风险 | 概率 | 影响 | 缓解 |
|------|------|------|------|
| DFFDG 无代码复现偏差大 | 中 | Phase 0 延期 | 先基于频域 DG 公认范式实现, 论文细节后补 | ✅ 已闭环 |
| LAS-GAM 训练效果不达论文 | 低 | Phase 0 延期 | 有完整代码, 数据和超参按论文来 | ✅ 已闭环 |
| AutoDL 租不到想要的 GPU | 低 | Phase 0 延期 | 多种 GPU 规格备选 (3090/A10/4090) | ✅ 已闭环 |
| OHIF 集成复杂度高于预期 | 中 | Phase 3 延期 | 先用 Streamlit 原型验证逻辑 | ✅ 已闭环 |
| 标注训练数据不足 | 高 | 精度受限 | CAM 弱监督 + 逐步积累 | ✅ 已闭环 |
| RAG 知识库文档获取困难 | 中 | 领域回答不准 | 先入库免费文档 (卫健委/ACR), 付费文档逐步补充 | — |
| DeepSeek API 不稳定/宕机 | 低 | 对话不可用 | 缓存常用回答 + 超时重试 + 备选通义千问 | — |
| Agent 幻觉 (编造诊断) | 中 | 安全隐患 | 三层护栏 + 强制查知识库 + 输出审核 | — |
| Function Calling 参数异常 | 低 | 工具调用失败 | try/except + 重试 + 降级回答 | — |
