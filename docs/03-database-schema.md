# MammoCoPilot 数据库设计 v1.0

PostgreSQL 16+

---

## ER 概览

```
patients 1───N studies 1───4 images
                 │
                 ├───1 diagnosis (1:1)
                 │       │
                 │       └───N annotations (via diagnosis_id)
                 │
                 ├───N annotations (via study_id)
                 │
                 ├───N conversations
                 │
                 └───1 report (1:1)
```

---

## 完整 DDL

```sql
-- ============================================================
-- 1. 患者
-- ============================================================
CREATE TABLE patients (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_code    VARCHAR(50) UNIQUE NOT NULL,
    age             INT CHECK (age >= 0 AND age <= 120),
    gender          VARCHAR(10) DEFAULT 'female',
    breast_density  VARCHAR(10),          -- ACR a/b/c/d
    medical_history JSONB DEFAULT '{}',   -- { "family_history": true, "prior_biopsy": false, ... }
    created_at      TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at      TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ============================================================
-- 2. 检查
-- ============================================================
CREATE TABLE studies (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_id      UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    study_date      DATE NOT NULL,
    modality        VARCHAR(10) DEFAULT 'MG',     -- MG=乳腺摄影
    description     TEXT,
    status          VARCHAR(20) DEFAULT 'uploaded',
        -- uploaded → screening → diagnosing → diagnosed → reported → signed

    -- 临床信息 (结构化)
    clinical_info   JSONB DEFAULT '{}',
        -- { "symptoms": "palpable lump", "duration_months": 3, "menopausal_status": "post" }

    -- AI 诊断快照 (冗余字段, 便于快速列表查询)
    stage1_risk     VARCHAR(20),                  -- normal / suspicious / urgent
    birads_overall  VARCHAR(3),
    malignancy_score FLOAT,

    created_at      TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at      TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_studies_patient ON studies(patient_id);
CREATE INDEX idx_studies_status ON studies(status);
CREATE INDEX idx_studies_date ON studies(study_date DESC);

-- ============================================================
-- 3. 图像
-- ============================================================
CREATE TABLE images (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id        UUID NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
    view            VARCHAR(10) NOT NULL CHECK (view IN ('L-CC', 'R-CC', 'L-MLO', 'R-MLO')),
    storage_path    VARCHAR(500) NOT NULL,            -- MinIO object key
    original_filename VARCHAR(255),
    mime_type       VARCHAR(50) DEFAULT 'application/dicom',
    file_size_bytes BIGINT,

    -- DICOM 元数据
    width           INT,
    height          INT,
    pixel_spacing_mm FLOAT,                           -- mm/pixel
    bits_stored     INT DEFAULT 12,
    window_center   FLOAT,
    window_width    FLOAT,
    laterality      VARCHAR(10),                      -- L / R
    dicom_tags      JSONB DEFAULT '{}',               -- 完整 DICOM 标签

    created_at      TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_images_study ON images(study_id);
CREATE UNIQUE INDEX idx_images_study_view ON images(study_id, view);

-- ============================================================
-- 4. 诊断结果
-- ============================================================
CREATE TABLE diagnoses (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id        UUID UNIQUE NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
    model_version   VARCHAR(50) NOT NULL,
    status          VARCHAR(20) DEFAULT 'pending',
        -- pending → running_stage1 → running_stage2 → completed → failed

    -- Stage 1
    stage1_risk     VARCHAR(20),          -- normal / suspicious / urgent
    stage1_confidence FLOAT,
    stage1_uncertainty FLOAT,
    stage1_latency_ms INT,
    escalated       BOOLEAN DEFAULT FALSE,

    -- Stage 2
    malignancy_score FLOAT,
    birads_overall  VARCHAR(3),
    fusion_prob     FLOAT,
    global_prob     FLOAT,
    local_prob      FLOAT,
    cam_prob        FLOAT,
    stage2_latency_ms INT,

    -- 结构化病灶
    lesions_json    JSONB,

    -- 双侧对比
    contralateral_comparison JSONB,

    -- 错误信息
    error_message   TEXT,

    created_at      TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_diagnoses_study ON diagnoses(study_id);

-- ============================================================
-- 5. 标注
-- ============================================================
CREATE TABLE annotations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id        UUID NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
    diagnosis_id    UUID REFERENCES diagnoses(id),
    image_id        UUID REFERENCES images(id),

    created_by      VARCHAR(20) NOT NULL CHECK (created_by IN ('AI', 'doctor')),
    status          VARCHAR(15) DEFAULT 'proposed'
                        CHECK (status IN ('proposed', 'confirmed', 'rejected', 'modified')),
    parent_id       UUID REFERENCES annotations(id),

    -- 几何 (统一用 GeoJSON 风格)
    geometry_type   VARCHAR(10) NOT NULL CHECK (geometry_type IN ('bbox', 'polygon', 'point')),
    coordinates     JSONB NOT NULL,
        -- bbox:   { "x": 120, "y": 340, "width": 45, "height": 38 }
        -- polygon:{ "points": [[x1,y1], [x2,y2], ...] }
        -- point:  { "x": 120, "y": 340 }

    -- 诊断属性
    finding_type    VARCHAR(30) CHECK (finding_type IN ('mass', 'calcification', 'asymmetry', 'architectural_distortion')),
    birads          VARCHAR(3),
    suspicion_level VARCHAR(10) CHECK (suspicion_level IN ('low', 'moderate', 'high')),
    ai_confidence   FLOAT,
    description     TEXT,

    -- 版本追踪
    version         INT DEFAULT 1,
    modified_by     VARCHAR(50),

    created_at      TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at      TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_annotations_study ON annotations(study_id);
CREATE INDEX idx_annotations_diagnosis ON annotations(diagnosis_id);
CREATE INDEX idx_annotations_status ON annotations(status);
CREATE INDEX idx_annotations_parent ON annotations(parent_id);

-- ============================================================
-- 6. 对话记录
-- ============================================================
CREATE TABLE conversations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id        UUID NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
    session_id      UUID NOT NULL,
    role            VARCHAR(10) NOT NULL CHECK (role IN ('user', 'agent', 'system')),
    content         TEXT NOT NULL,
    intent_parsed   JSONB,             -- 用户消息的 LLM 解析结果
    actions_taken   JSONB,             -- agent 执行的操作 [{ "type": "annotate", "ids": [...] }]
    guardrail_hits  JSONB DEFAULT '[]',-- 触发的护栏 [{ "layer": 1, "rule": "injection_detected" }]
    latency_ms      INT,
    created_at      TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_conversations_study ON conversations(study_id);
CREATE INDEX idx_conversations_session ON conversations(session_id);

-- ============================================================
-- 7. 报告
-- ============================================================
CREATE TABLE reports (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    study_id        UUID UNIQUE NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
    diagnosis_id    UUID REFERENCES diagnoses(id),
    version         INT DEFAULT 1,

    content         TEXT,               -- Markdown 格式的自然语言报告
    content_structured JSONB,           -- 结构化 JSON

    status          VARCHAR(15) DEFAULT 'draft'
                        CHECK (status IN ('draft', 'reviewed', 'signed')),
    reviewed_by     VARCHAR(50),
    signed_at       TIMESTAMP WITH TIME ZONE,

    created_at      TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at      TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_reports_study ON reports(study_id);

-- ============================================================
-- 8. 模型版本管理
-- ============================================================
CREATE TABLE model_versions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    model_name      VARCHAR(50) NOT NULL,         -- lasgam | dffdg | screen
    version         VARCHAR(20) NOT NULL,          -- v2.1
    checkpoint_path VARCHAR(500),                  -- MinIO path
    config_json     JSONB,                         -- 模型配置
    metrics_json    JSONB,                         -- 验证指标
    is_active       BOOLEAN DEFAULT FALSE,
    deployed_at     TIMESTAMP WITH TIME ZONE,
    created_at      TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE UNIQUE INDEX idx_model_versions_name_ver ON model_versions(model_name, version);

-- ============================================================
-- 9. 审计日志
-- ============================================================
CREATE TABLE audit_logs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         VARCHAR(50),
    action          VARCHAR(50) NOT NULL,           -- diagnosis.requested | annotation.confirmed | report.signed
    resource_type   VARCHAR(30) NOT NULL,           -- study | diagnosis | annotation | report
    resource_id     UUID,
    details         JSONB,
    ip_address      INET,
    created_at      TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_audit_logs_user ON audit_logs(user_id);
CREATE INDEX idx_audit_logs_resource ON audit_logs(resource_type, resource_id);
CREATE INDEX idx_audit_logs_created ON audit_logs(created_at DESC);
```

---

## 标注状态机

```
                  AI 预标注
                      │
                      ▼
              ┌──────────────┐
              │   proposed   │
              └──┬───┬───┬──┘
                 │   │   │
         确认    │   │   │  驳回
                 ▼   │   ▼
        ┌──────────┐ │ ┌──────────┐
        │confirmed │ │ │ rejected │
        └──────────┘ │ └────┬─────┘
                      │     │ (如果是从 AI 标注修改)
              修改    │     │ parent_id → 原AI标注
                      ▼     ▼
              ┌──────────────┐
              │   modified   │ ← 新建, parent_id → 原标注
              └──────────────┘   (原标注同时 status→rejected)
```

---

## 检查状态流转

```
uploaded → screening → diagnosing → diagnosed → reported → signed
   │           │           │
   │    (Stage1正在跑) (Stage2正在跑)
   │
   (刚上传, 尚未触发诊断)
```
