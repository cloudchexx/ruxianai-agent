# AGENTS.md — MammoCoPilot

## Status

| Phase | Status |
|-------|--------|
| 0: 模型训练 | ✅ LAS-GAM AUC 0.834, DFFDG AUC 0.762 |
| 1: 基础设施 | ✅ 42 py files, 10 tests passing, FastAPI deployed |
| 2: 诊断引擎 | ✅ 14 engine/annotation/API files, server running |
| 3: 前端 & 标注 | ✅ React+Vite+TS, OHIF 4-view, annotation CRUD, CAM heatmap, WebSocket |
| 4: 对话 & 报告 | ✅ Agent Loop (DeepSeek V4 Flash) + RAG (SiliconFlow/Qwen3-Embedding-4B, 232 chunks) + BI-RADS reports |
| 5: 打磨 & 增强 | ✅ SSE streaming, 8 tools, dark mode, client CAM, W/L+zoom+pan, demo mode, PDF export, KB expanded |

## Architecture

2-stage cascade: DFFDG per-view screening → LAS-GAM 4-view diagnosis (CAM + SSIM asymmetry + 3-branch classification) → BI-RADS + lesion annotations + CAM heatmap overlay with breast mask.

Agent Loop: DeepSeek V4 Flash (OpenAI-compatible) + 8 Function Calling tools (search_knowledge_base, get_lesion_detail, get_diagnosis_summary, render_roi, compare_views, measure_lesion, generate_report, get_study_history). RAG via ChromaDB + SiliconFlow API embeddings (Qwen/Qwen3-Embedding-4B, 2560-dim) with async KB search (httpx). 3-layer safety guardrails (medical boundary, injection detection, PHI redaction). BI-RADS report workflow: draft → reviewed → signed. SSE streaming for real-time chat responses. Enhanced system prompt with 5 few-shot examples.

Backend: `backend/` package. FastAPI + SQLAlchemy 2.0 async + aioboto3 (MinIO / local storage fallback) + pydicom + asyncio + WebSocket.

Frontend: `frontend/` package. React 18 + Vite + TypeScript + Tailwind CSS 4 + Zustand + React Query. OHIF-style 4-view mammography viewer with annotation overlay, drawing tools, CAM heatmap toggle, AI chat panel, and BI-RADS report panel. Proxy to AutoDL backend at `https://u528859-78351e099688.westd.seetacloud.com:8443`.

## Critical gotchas

### Python 3.8 on AutoDL — multiple syntax restrictions
AutoDL base image (`base-image-l2t43iu6uk`) is **Python 3.8**. These ALL fail:
- `X | None` union syntax → use `Optional[X]` from `typing`
- `list[X]`, `dict[K,V]`, `tuple[X,Y]` in annotations → use `List`, `Dict`, `Tuple`
- `typing.Annotated` → use `typing_extensions.Annotated`

`from __future__ import annotations` alone is NOT enough — SQLAlchemy and Pydantic evaluate annotations at runtime.
Install `eval_type_backport` for Pydantic runtime evaluation. All backend files have been fixed for 3.8.

### Dual normalization — do NOT mix
- LAS-GAM: `mean=[0.203,0.203,0.203], std=[0.148,0.148,0.148]` (mammogram-specific)
- DFFDG: `mean=[0.485,0.456,0.406], std=[0.229,0.224,0.225]` (ImageNet — ResNet-50 pretrained)
Mixing them silently degrades accuracy.

### GMIC model file has hyphen in filename
`engine/lasgam/lasgam-128-6.py` — cannot use regular `import`. Must use `importlib.util.spec_from_file_location()`.

### SSIM from piqa, not skimage
`lasgam-128-6.py` imports `from piqa import SSIM`. skimage import is commented out.

### DFFDG training: do NOT use paper's SGD
Use **AdamW lr=5e-5 + CosineAnnealingLR + gradient clipping (max_norm=1.0)**.

### `.ipynb_checkpoints` crashes training
```bash
find /root/autodl-tmp/data -name '.ipynb_checkpoints' -exec rm -rf {} +
```

### `asyncio.to_thread` — Python 3.9+ only
AutoDL Python 3.8 does not have `asyncio.to_thread`. Use `loop.run_in_executor(None, fn)` instead.
See `backend/utils/compat.py` for the `run_in_thread` helper.

### DICOM pixel data incompatibility
INbreast and some other datasets have compressed/truncated pixel data that pydicom can't decode via `pixel_array`. Fallback: read raw `PixelData` and reshape manually using `Rows`×`Columns` tags.
See `backend/utils/image_utils.py` → `bytes_to_pil()`.

### WebSocket requires `websockets` package
```bash
pip install websockets
```

### MinIO not required for dev
Storage auto-detects MinIO unavailability and falls back to local filesystem (`backend/local_storage/`). No configuration needed.

### INbreast filename view detection
Filenames use `ML` (not `MLO`) and `LEFT`/`RIGHT` (not `L`/`R`). Both patterns are handled in `_view_from_metadata()`.

### Agent role: `assistant` not `agent`
DeepSeek API only accepts `system`, `user`, `assistant`, `tool` roles. Chat endpoint maps `agent` → `assistant` when loading conversation history. New messages are saved with `assistant` role.

### ChromaDB + Python 3.8 posthog incompatibility
ChromaDB's posthog dependency uses PEP 585 syntax (`dict[str, ...]`, `list[int]`). Mitigation: `ANONYMIZED_TELEMETRY=False` env var, plus `from __future__ import annotations` patch on posthog package files.

### HuggingFace blocked in China → SiliconFlow API
`hf-mirror.com` or `source /etc/network_turbo` on AutoDL can accelerate HF access. For production, use SiliconFlow cloud embedding API (`Qwen/Qwen3-Embedding-4B`, 2560-dim) instead of local BGE model. API is OpenAI SDK compatible, base URL `https://api.siliconflow.cn/v1`.

### .env file location on AutoDL
`run_server.py` reads `/root/autodl-tmp/work/.env` at startup for API keys. Required keys: `DEEPSEEK_API_KEY`, `SILICONFLOW_API_KEY`.

## Environment

- **Dev machine**: Windows 11, no GPU. **Never run training or model inference locally.**
- **AutoDL API**: Token in `.env`. Base URL `https://api.autodl.com`.
- **SSH**: Always `python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_execute.py" <alias> "<cmd>"`. Upload: `ssh_upload.py`, download: `ssh_download.py`. **Never raw ssh/scp.**
- **SSH quoting trap**: PowerShell eats `$`, `\`, quotes in commands. Prefer uploading `.sh` or `.py` scripts and running those instead of inline commands.
- **Remote Python**: `/root/miniconda3/bin/python`. `pip` needs full path too.
- **LLM**: DeepSeek V4 Flash external API + SiliconFlow embeddings API. **Never deploy LLM locally.**

## AutoDL instances

**当前开发容器**: `mammo-new` — 这是从旧实例克隆的新副本。所有开发、部署、测试都在此容器上进行。

> ⚠️ 旧实例 `mammo-joint` 因原区域 GPU 资源不足已无法开机，代码和权重已镜像到新实例。不要尝试连接旧实例。

| Instance | UUID | Alias | GPU | Status |
|----------|------|-------|-----|--------|
| **当前开发** | `pro-78351e099688` | `mammo-new` | RTX 4080 SUPER 32G | 🟢 running |
| 联合推理 (旧, 已废弃) | `pro-7835bd3832f7` | `mammo-joint` | RTX 4090 48G | ⚫ 资源不足, 不可用 |

`mammo-new`: ¥1.68/h, west-D, SSH `connect.westd.seetacloud.com:51606`, proxy `127.0.0.1:6006` → `https://u528859-78351e099688.westd.seetacloud.com:8443`.

> 已释放: mammo-train (`pro-78359f0e5695`), mammo-dffdg (`pro-7835d3186050`)。权重已下载本地。

### Creating new instances
- Spec UUIDs: `v-48g` (4090 48G), `v-48g-350w` (3090 48G), `5090-p` (5090 32G)
- Base image: `base-image-l2t43iu6uk` (PyTorch 2.0, CUDA 11.8, Python 3.8)
- API: `POST /api/v1/dev/instance/pro/create` → detailed ops: `scripts/AUTODL_OPS.md`

## Key files

| File | Role |
|------|------|
| `backend/main.py` | FastAPI app entry (lifespan creates SQLite tables) |
| `backend/engine/lasgam.py` | LAS-GAM inference wrapper (GMICWithCAM, predict) |
| `backend/engine/dffdg.py` | DFFDG inference wrapper (predict_single, predict_views) |
| `backend/engine/diagnosis.py` | 2-stage pipeline orchestrator (DiagnosisPipeline.run) |
| `backend/engine/birads.py` | BI-RADS 1-5 classification |
| `backend/engine/cam_roi.py` | CAM heatmap + ROI extraction + breast mask |
| `backend/utils/image_utils.py` | `bytes_to_pil()` — DICOM/JPEG/PNG → PIL conversion |
| `backend/utils/compat.py` | Python 3.8 `run_in_thread` (replaces `asyncio.to_thread`) |
| `backend/api/v1/endpoints/diagnosis.py` | POST /diagnose (202 async) + GET /diagnoses/{id} + GET /studies/{id}/diagnosis + saves CAM + stage2_raw |
| `backend/api/v1/endpoints/studies.py` | Study CRUD (upload, list, detail) |
| `backend/api/v1/endpoints/images.py` | DICOM download + render (with CAM heatmap + annotation overlays) + GET /images/{id}/cam-data |
| `backend/api/v1/endpoints/annotations.py` | Annotation CRUD (5 endpoints, WebSocket broadcast) |
| `backend/api/v1/endpoints/ws.py` | WebSocket /ws/sessions/{study_id} real-time sync |
| `backend/api/v1/endpoints/chat.py` | Agent chat + conversation history + POST /chat/stream (SSE streaming) |
| `backend/api/v1/endpoints/reports.py` | BI-RADS report CRUD + sign-off (draft → reviewed → signed) |
| `backend/llm/agent.py` | MammoAgent — ReAct loop + chat_stream() SSE streaming (DeepSeek function calling, max 8 steps) |
| `backend/llm/tools.py` | ToolRegistry — 8 Function Calling tools (added get_study_history, enhanced render_roi/generate_report) |
| `backend/llm/kb_search.py` | ChromaDB + SiliconFlow API (Qwen3-Embedding-4B, 2560d) — async search via httpx + run_in_thread |
| `backend/llm/kb_loader.py` | MedicalChunker — medical guideline document chunking with protected spans |
| `backend/llm/guardrails.py` | 3-layer safety: medical boundary, injection detection, PHI redaction |
| `backend/llm/prompts.py` | System prompt template + 5 few-shot examples + study context builder |
| `backend/api/ws_manager.py` | Singleton WebSocket connection manager + broadcast helpers |
| `backend/services/storage.py` | S3/MinIO + local filesystem fallback storage |
| `backend/db/session.py` | Async engine (auto-detects SQLite, skips pool args) |
| `backend/core/config.py` | Pydantic BaseSettings (reads `.env`) |
| `engine/dffdg/dffdg.py` | DFFDG model definition (DFFM + FFM) |
| `engine/lasgam/lasgam-128-6.py` | GMIC model definition (4-view + CAM + SSIM) |
| `scripts/joint_inference.py` | Standalone inference script (DFFDG + LAS-GAM) |
| `scripts/run_server.py` | FastAPI startup (sets env vars + checkpoint paths) |
| `scripts/AUTODL_OPS.md` | ★ AutoDL ops cheatsheet |
| `docs/07-development-roadmap.md` | Phase plan |
| `docs/04-model-integration.md` | DFFDG + LAS-GAM integration spec |
| `docs/08-deployment.md` | Deployment guide + current env |
| `frontend/src/pages/StudyViewer.tsx` | 4-view mammography workstation (viewer + toolbar + sidebar) |
| `frontend/src/pages/UploadStudy.tsx` | Study upload page (DICOM/JPEG/PNG drag & drop) |
| `frontend/src/components/viewer/ViewerGrid.tsx` | 2×2 viewport grid + CAM heatmap overlay + server PNG fallback |
| `frontend/src/components/viewer/CamHeatmapOverlay.tsx` | Client-side Canvas CAM rendering with interactive controls (opacity, threshold, colormap, SSIM) |
| `frontend/src/components/tools/CamControls.tsx` | Floating CAM control panel — opacity slider, colormap selector, SSIM/ROI toggles |
| `frontend/src/components/tools/DrawingCanvas.tsx` | Manual annotation drawing (bbox/polygon/point) |
| `frontend/src/components/annotations/AnnotationOverlay.tsx` | SVG annotation overlay renderer |
| `frontend/src/components/chat/ChatPanel.tsx` | AI chat panel — streaming messages, markdown, tool calls, guardrails |
| `frontend/src/components/report/ReportPanel.tsx` | BI-RADS report panel — view/edit/sign workflow + PDF export |
| `frontend/src/store/chatStore.ts` | Zustand store for chat sessions/messages + streaming state |
| `frontend/src/components/DemoBanner.tsx` | Demo mode banner (fixed gradient bar) |
| `frontend/src/components/GuidedTour.tsx` | 8-step interactive guided walkthrough overlay |
| `frontend/src/utils/demoData.ts` | Pre-built demo data (study, annotations, conversations, report) |
| `frontend/src/styles/theme.css` | Dark/light mode CSS design system (4 bg tiers, 3 text tiers, 18 utility classes) |
| `frontend/src/hooks/useKeyboardShortcuts.tsx` | Keyboard shortcuts hook (1-4 tabs, Esc, Space, Ctrl+S, ? help) |
| `frontend/src/hooks/useCamData.ts` | React Query hook for fetching CAM data from API |
| `frontend/src/components/viewer/colormap.ts` | 5 colormap LUT generators (Jet, Viridis, Hot, Inferno, Turbo) |
| `scripts/build_knowledge_base.py` | Chunk + embed documents → ChromaDB via SiliconFlow API |
| `scripts/deploy_backend.sh` | Deploy: kill old server, extract backend.zip, restart |
| `scripts/clean_restart.sh` | Kill old uvicorn + restart with fresh server.log |

## Server commands

### Start / restart
```powershell
# Upload startup + restart scripts
$env:MSYS_NO_PATHCONV = "1"
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_upload.py" mammo-new ".\scripts\run_server.py" "/root/autodl-tmp/work/run_server.py"
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_upload.py" mammo-new ".\scripts\clean_restart.sh" "/root/autodl-tmp/work/clean_restart.sh"

# Run restart (nohup due to SSH timeout)
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_execute.py" mammo-new "nohup bash /root/autodl-tmp/work/clean_restart.sh > /tmp/restart.log 2>&1 &"
```

> ⚠️ `pkill -9 -f uvicorn` and `fuser -k 6006/tcp` are unreliable on AutoDL. Use `kill -9 <PID>` targeting the specific python process if restart doesn't take effect. Check with `ps aux | grep run_server`.

### Upload backend code (zip method — reliable)
```powershell
Compress-Archive -Path ".\backend\*" -DestinationPath "$env:TEMP\backend.zip" -Force
$env:MSYS_NO_PATHCONV = "1"
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_upload.py" mammo-new "$env:TEMP\backend.zip" "/root/autodl-tmp/work/backend.zip"
# Then SSH: rm -rf /root/autodl-tmp/work/backend && unzip -q /root/autodl-tmp/work/backend.zip -d /root/autodl-tmp/work/backend
```

### Health check
```powershell
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_execute.py" mammo-new "curl -s http://127.0.0.1:6006/api/v1/health"
```
Public: `https://u528859-78351e099688.westd.seetacloud.com:8443/api/v1/health`

### Build knowledge base
```powershell
# Upload sources + script
$env:MSYS_NO_PATHCONV = "1"
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_upload.py" mammo-new ".\scripts\build_kb_on_server.sh" "/root/autodl-tmp/work/build_kb_on_server.sh"

# Run (nohup)
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_execute.py" mammo-new "nohup bash /root/autodl-tmp/work/build_kb_on_server.sh > /tmp/build_kb.log 2>&1 &"
```

### Joint inference (standalone)
```powershell
python "C:\Users\CloudChexx\.claude\skills\ssh-skill\scripts\ssh_execute.py" mammo-new "cd /root/autodl-tmp/work && /root/miniconda3/bin/python joint_inference.py --max-patients 10"
```

## Tests

```bash
# Local (SQLite in-memory, no external services needed)
pytest tests/ -v

# 10 tests covering health, studies CRUD, image endpoints
# conftest.py monkey-patches create_async_engine for SQLite + strips pool args
```

## Deployment checklist (new instance)

1. Power on via AutoDL API
2. Add SSH host alias to `~/.ssh/config`
3. `pip install fastapi uvicorn sqlalchemy aioboto3 pydicom pydantic-settings httpx python-multipart asyncpg eval_type_backport aioboto3 websockets chromadb openai langchain sentence-transformers`
4. Upload `backend.zip` → extract to `/root/autodl-tmp/work/backend/`
5. Upload `engine/` model files to `/root/autodl-tmp/work/engine/`
6. Verify checkpoints at `/root/autodl-tmp/work/checkpoints/`
7. Create `/root/autodl-tmp/work/.env` with `DEEPSEEK_API_KEY` and `SILICONFLOW_API_KEY`
8. Upload knowledge sources to `/root/autodl-tmp/work/knowledge_sources/`
9. Run `python build_knowledge_base.py --source-dir knowledge_sources/` to build ChromaDB
10. Start with `run_server.py` (sets env vars + checkpoint paths + launches uvicorn on port 6006)
11. Frontend: `cd frontend && npm install && npm run dev` (proxy to backend at localhost:5173)

## Conventions

- Backend code in `backend/`, model code in `engine/`, scripts in `scripts/`
- Model weights in `models/checkpoints/` (gitignored). Remote: `/root/autodl-tmp/work/checkpoints/`
- LLM safety: medical decisions from PyTorch models only. LLM does translation + coordination.
- Models lazy-loaded (first inference creates singleton) — 485MB total, do not load at import time
- SQLite for dev: file-based at `data/mammocopilot.db` (persists across restarts on `/root/autodl-tmp/`). Tables auto-created in lifespan. PostgreSQL for production via Alembic migrations.
- Frontend dev proxy (`npm run dev`) → AutoDL backend; production build (`npm run build`) → same-origin deployment
- CAM heatmaps saved during diagnosis to `heatmaps/{study_id}/{view}_cam.png` in local storage; raw CAM data (19×19 array + SSIM + ROI) saved to `stage2_raw` JSON column
- Client-side CAM rendering via Canvas2D with bilinear upsampling (60fps); falls back to server-side PNG for CC views
- Breast masks saved to `masks/{study_id}/{view}_mask.png` for clipping heatmaps to breast tissue only
- Upload supports DICOM (.dcm), JPEG (.jpg/.jpeg), and PNG (.png) — view determined from filename if no DICOM tags
- Dark mode via CSS custom properties (`.dark` class on `<html>`), toggled by Layout.tsx button, persisted in localStorage
