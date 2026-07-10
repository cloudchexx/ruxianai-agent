# MammoCoPilot API 规范 v1.0

Base URL: `http://{host}:8000/api/v1`

## 通用约定

- 所有请求/响应使用 JSON
- 认证: Bearer Token (JWT)
- 时间戳: ISO 8601 (UTC)
- 分页: `?offset=0&limit=20`
- 错误响应: `{ "error": { "code": "...", "message": "..." } }`

---

## 1. 检查 (Studies)

### POST /studies/upload
上传四视图乳腺摄影。

**Request**: `multipart/form-data`
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| files | File[] | ✅ | 4 个 DICOM 或 PNG 文件 |
| patient_code | string | ✅ | 患者脱敏ID |
| study_date | string | | 检查日期 (YYYY-MM-DD) |
| metadata | JSON | | 临床元数据 (年龄, 病史等) |

**Response** (201):
```json
{
  "study_id": "uuid",
  "patient_id": "uuid",
  "images": [
    { "id": "uuid", "view": "L-CC", "preview_url": "/images/uuid/preview" },
    { "id": "uuid", "view": "L-MLO", "preview_url": "/images/uuid/preview" },
    { "id": "uuid", "view": "R-CC", "preview_url": "/images/uuid/preview" },
    { "id": "uuid", "view": "R-MLO", "preview_url": "/images/uuid/preview" }
  ]
}
```

**Errors**: 400 (不足4张图), 409 (患者ID重复), 415 (不支持格式)

### GET /studies
列出检查。

**Query**: `?patient_code={}&status={}&date_from={}&date_to={}&offset=0&limit=20`

**Response** (200):
```json
{
  "total": 150,
  "items": [
    {
      "study_id": "uuid",
      "patient_code": "P001",
      "study_date": "2026-07-01",
      "status": "diagnosed",      // uploaded | screening | diagnosed | reported | signed
      "stage1_risk": "suspicious",
      "birads": "4C",
      "created_at": "2026-07-01T10:30:00Z"
    }
  ]
}
```

### GET /studies/{study_id}
获取检查详情 + 所有诊断和标注。

**Response** (200):
```json
{
  "study_id": "uuid",
  "patient_code": "P001",
  "study_date": "2026-07-01",
  "images": [
    { "id": "uuid", "view": "L-CC", "url": "/api/v1/images/uuid/dicom" }
  ],
  "diagnosis": { /* 见 diagnoses */ },
  "annotations": [ /* 见 annotations */ ],
  "report": { /* 见 reports */ }
}
```

---

## 2. 诊断 (Diagnoses)

### POST /studies/{study_id}/diagnose
触发诊断流水线 (异步)。

**Response** (202):
```json
{
  "diagnosis_id": "uuid",
  "status": "pending",       // pending | screening | diagnosing | completed | failed
  "stage1_result": null
}
```

### GET /diagnoses/{diagnosis_id}
获取诊断结果 (轮询直到 completed/failed)。

**Response** (200):
```json
{
  "diagnosis_id": "uuid",
  "study_id": "uuid",
  "model_version": "lasgam-v2.1",
  "status": "completed",

  "stage1": {
    "risk": "suspicious",           // normal | suspicious | urgent
    "confidence": 0.92,
    "uncertainty": 0.15,
    "escalated": true,
    "latency_ms": 1200
  },

  "stage2": {
    "malignancy_score": 0.87,
    "birads_overall": "4C",
    "fusion_prob": 0.87,
    "global_prob": 0.82,
    "local_prob": 0.79,
    "cam_prob": 0.91,
    "latency_ms": 3800
  },

  "lesions": [
    {
      "id": "L1",
      "view": "L-MLO",
      "bbox": { "x": 120, "y": 340, "w": 45, "h": 38 },
      "polygon": [[120,340], [165,340], [165,378], [120,378]],
      "type": "mass",                   // mass | calcification | asymmetry | distortion
      "birads": "4B",
      "suspicion": "high",
      "confidence": 0.91,
      "size_mm": { "width": 12.3, "height": 8.7 },
      "freq_anomaly_band": "mid-high",  // DFFDG 频带特征
      "distance_to_chest_wall_mm": 45.2,
      "description": "irregular mass with spiculated margins"
    },
    {
      "id": "L2",
      "view": "L-MLO",
      "bbox": { "x": 200, "y": 500, "w": 20, "h": 15 },
      "type": "calcification",
      "birads": "2",
      "suspicion": "low",
      "confidence": 0.95,
      "freq_anomaly_band": "high",
      "description": "scattered benign calcifications"
    }
  ],

  "contralateral_comparison": {
    "asymmetry_score": 0.73,
    "findings": "L-MLO 上象限不对称, R-MLO 对应区域正常"
  }
}
```

---

## 3. 标注 (Annotations)

### GET /studies/{study_id}/annotations
获取检查的所有标注。

**Query**: `?status=proposed&created_by=AI`

**Response** (200):
```json
{
  "annotations": [
    {
      "id": "uuid",
      "diagnosis_id": "uuid",
      "image_id": "uuid",
      "view": "L-MLO",
      "created_by": "AI",
      "status": "proposed",         // proposed | confirmed | rejected | modified
      "parent_id": null,
      "geometry": {
        "type": "bbox",             // bbox | polygon | point
        "coordinates": [120, 340, 45, 38]
      },
      "finding": {
        "type": "mass",             // mass | calcification | asymmetry | distortion
        "birads": "4B",
        "suspicion": "high"
      },
      "ai_confidence": 0.91,
      "description": "不规则肿块, 毛刺边缘",
      "created_at": "2026-07-01T10:30:01Z",
      "updated_at": "2026-07-01T10:35:00Z"
    }
  ]
}
```

### POST /annotations
创建标注 (医生手动或 AI 自动)。

**Request**:
```json
{
  "study_id": "uuid",
  "image_id": "uuid",
  "diagnosis_id": "uuid",
  "geometry": { "type": "bbox", "coordinates": [120, 340, 45, 38] },
  "finding": { "type": "mass", "birads": "4A", "suspicion": "moderate" },
  "description": "医生手动标注"
}
```

**Response** (201): 同上 annotation 对象, `created_by="doctor"`, `status="confirmed"`

### PUT /annotations/{id}
修改标注。修改 AI 标注时, `parent_id` 指向原标注 + 原标注 status→rejected。

### PATCH /annotations/{id}/status
更改标注状态。`{ "status": "confirmed" | "rejected" }`

## 3. 标注 (Annotations) — ✅ 已实现

### DELETE /annotations/{id}
删除标注 (仅限 status=proposed 且 created_by=doctor 的标注)。

**Implemented extras**:
- `GET /annotations/{id}` — 获取单个标注
- WebSocket 实时广播: `annotation.created` / `annotation.updated` / `annotation.deleted`
- AI 标注修改: 原标注 status→rejected, 新建 modified 标注 (parent_id 指向原标注)
- Doctor 标注修改: in-place 更新

---

## 4. 对话 (Chat) — Agent Loop v2.0

Agent 对话引擎使用 DeepSeek V4 Flash + Function Calling + RAG。详见 [`docs/06-nl-interaction.md`](06-nl-interaction.md)。

### POST /studies/{study_id}/chat
向 Agent 发送消息。Agent 自动决定调用哪些工具 (病灶查询/知识库检索/ROI渲染等), 多轮推理后返回最终回答。

**Request**:
```json
{
  "session_id": "uuid",
  "message": "为什么 A1 判断为 4B 而不是 4A？"
}
```

**Response** (200):
```json
{
  "reply": "根据BI-RADS第5版, A1判断为4B的主要依据:\n1. 形态: 不规则肿块, 伴毛刺状边缘\n2. CAM显著性: 激活值0.91\n3. 频带异常: 中高频带\n综合判断为4B。恶性概率10-50%。",
  "actions": [
    {"tool": "get_lesion_detail", "args": {"lesion_id": "A1"}, "result": "found"},
    {"tool": "search_knowledge_base", "args": {"query": "BI-RADS 4B 分类标准"}, "result": "3 chunks"}
  ],
  "guardrail_hit": false
}
```

**Errors**: 400 (不支持的命令), 403 (护栏拦截, 见 `guardrail_hit: true`), 422 (多次重试后无法回答)

**Agent 可用工具**:
| 工具 | 功能 |
|------|------|
| `search_knowledge_base` | RAG 知识库检索 (BI-RADS/指南/报告规范) |
| `get_lesion_detail` | 单个病灶详细信息 |
| `get_diagnosis_summary` | 当前检查诊断概要 |
| `render_roi` | 渲染病灶区域 CAM 热力图 |
| `compare_views` | 双侧/同侧视图对比 |
| `measure_lesion` | 病灶尺寸和胸壁距离测量 |
| `generate_report` | BI-RADS 报告生成 |

### GET /studies/{study_id}/conversations
获取对话历史。支持按 session_id 筛选。

**Query**: `?session_id={}&limit=50`

**Response** (200):
```json
{
  "messages": [
    {
      "id": "uuid",
      "role": "user",
      "content": "为什么 A1 判断为 4B 而不是 4A？",
      "created_at": "2026-07-09T10:30:00Z"
    },
    {
      "id": "uuid",
      "role": "agent",
      "content": "根据BI-RADS第5版...",
      "actions_taken": [...],
      "guardrail_hits": [],
      "latency_ms": 1200,
      "created_at": "2026-07-09T10:30:02Z"
    }
  ]
}
```

---

## 5. 报告 (Reports)

报告由 Agent 驱动生成，基于 CV 模型诊断数据 + RAG 知识库模板。支持完整生成和增量修改。

### POST /reports/generate
触发报告生成。Agent 调用 `generate_report` 工具，从诊断数据填充 BI-RADS 模板。

**Request**:
```json
{
  "study_id": "uuid",
  "action": "generate_full",
  "audience": "breast_surgeon"
}
```

**Response** (202):
```json
{
  "report_id": "uuid",
  "status": "generating"
}
```

### GET /reports/{id}
获取报告 (含 Markdown 和结构化 JSON 双格式)。

**Response** (200):
```json
{
  "report_id": "uuid",
  "study_id": "uuid",
  "status": "draft",
  "content": "**BI-RADS 评估: 4C — 高度怀疑恶性**\n\n**检查**: 双侧乳腺摄影 (CC + MLO)\n...",
  "content_structured": {
    "birads": "4C",
    "findings": [
      {
        "location": "左乳外上象限",
        "view": "L-MLO",
        "type": "肿块",
        "size": "12.3 × 8.7 mm",
        "characteristics": "不规则, 毛刺边缘",
        "birads_descriptor": "4B"
      }
    ],
    "comparison": "与既往检查对比无明显变化 (如有)",
    "recommendation": "建议超声引导下穿刺活检"
  },
  "created_at": "2026-07-01T10:40:00Z"
}
```

### PUT /reports/{id}
医生编辑报告内容。可修改 Markdown `content` 或结构化 `content_structured`。

**Request**:
```json
{
  "content": "**BI-RADS 评估: 4C — 高度怀疑恶性**\n\n...医生修改后的内容...",
  "content_structured": {
    "findings": [...],
    "recommendation": "建议超声引导下穿刺活检 + 乳腺MRI进一步评估"
  }
}
```

### PATCH /reports/{id}/status
签审报告。状态流转: `draft` → `reviewed` → `signed`。

**Request**: `{ "status": "signed", "signed_by": "doctor_id" }`

**Response** (200):
```json
{
  "report_id": "uuid",
  "status": "signed",
  "signed_by": "doctor_id",
  "signed_at": "2026-07-09T15:30:00Z"
}
```

---

## 6. 图像服务

### GET /images/{image_id}/render
Server-side rendered image with overlays. ✅ 已实现 CAM 热力图 + 标注叠加.

**Query**: `?overlays=heatmap,annotations&format=png&width=1200`

**Overlay types**:
- `heatmap` — CAM activation map (jet colormap, breast-masked, 60% alpha)
- `annotations` — confirmed/proposed annotation markers (bbox/polygon with labels)

**Response**: `image/png`

**CAM heatmap details**:
- Generated during diagnosis from LAS-GAM 19×19 CAM → 600×600 via bilinear upsampling
- Saved as `heatmaps/{study_id}/{view}_cam.png` in storage
- Breast mask (`masks/{study_id}/{view}_mask.png`) clips heatmap to breast tissue only
- Fallback: if CAM data unavailable, renders lesion bbox rectangles instead

### GET /images/{image_id}/dicom
原始 DICOM 文件。**Response**: `application/dicom`

---

## 7. WebSocket

### WS /ws/sessions/{study_id}
实时同步通道。

**Server → Client 事件**:
```json
{ "event": "annotation.created", "data": { "annotation_id": "uuid" } }
{ "event": "annotation.updated", "data": { "annotation_id": "uuid", "changes": {...} } }
{ "event": "annotation.deleted", "data": { "annotation_id": "uuid" } }
{ "event": "diagnosis.progress", "data": { "stage": "screening", "progress": 0.5 } }
{ "event": "diagnosis.completed", "data": { "diagnosis_id": "uuid" } }
```

**Client → Server 事件**:
```json
{ "event": "subscribe_view", "data": { "view": "L-MLO" } }
{ "event": "viewport_change", "data": { "view": "L-MLO", "zoom": 1.5, "pan": [100,200] } }
```

---

## 错误码

| Code | Description |
|------|-------------|
| 400 | 请求参数错误 |
| 401 | 未认证 |
| 403 | 无权限 |
| 404 | 资源不存在 |
| 409 | 冲突 (重复上传等) |
| 415 | 不支持的媒体类型 |
| 422 | 语义错误 (LLM 无法解析意图等) |
| 429 | 请求频率超限 |
| 500 | 服务器内部错误 |
| 503 | 模型推理中, 稍后重试 |
