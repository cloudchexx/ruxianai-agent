// ─── Demo Mode Data ──────────────────────────────────────────────────────────
//
// Pre-crafted demo content for the guided walkthrough when no backend is
// connected. All data is purely illustrative for the demo tour.

import type {
  StudyDetailResponse,
  AnnotationResponse,
  DiagnosisResponse,
  ConversationMessage,
  ConversationSession,
  ReportResponse,
  ImageResponse,
} from '@/types/api'

// ─── Demo Images ─────────────────────────────────────────────────────────────

export const DEMO_IMAGES: ImageResponse[] = [
  {
    id: 'demo-img-lcc',
    study_id: 'demo-study',
    view: 'L-CC',
    storage_path: 'demo/L-CC.png',
    original_filename: 'demo_LCC.dcm',
    mime_type: 'image/png',
    file_size_bytes: 102400,
    width: 1024,
    height: 2048,
    laterality: 'L',
    created_at: '2026-06-15T08:00:00Z',
  },
  {
    id: 'demo-img-rcc',
    study_id: 'demo-study',
    view: 'R-CC',
    storage_path: 'demo/R-CC.png',
    original_filename: 'demo_RCC.dcm',
    mime_type: 'image/png',
    file_size_bytes: 102400,
    width: 1024,
    height: 2048,
    laterality: 'R',
    created_at: '2026-06-15T08:00:00Z',
  },
  {
    id: 'demo-img-lmlo',
    study_id: 'demo-study',
    view: 'L-MLO',
    storage_path: 'demo/L-MLO.png',
    original_filename: 'demo_LMLO.dcm',
    mime_type: 'image/png',
    file_size_bytes: 102400,
    width: 1024,
    height: 2048,
    laterality: 'L',
    created_at: '2026-06-15T08:00:00Z',
  },
  {
    id: 'demo-img-rmlo',
    study_id: 'demo-study',
    view: 'R-MLO',
    storage_path: 'demo/R-MLO.png',
    original_filename: 'demo_RMLO.dcm',
    mime_type: 'image/png',
    file_size_bytes: 102400,
    width: 1024,
    height: 2048,
    laterality: 'R',
    created_at: '2026-06-15T08:00:00Z',
  },
]

// ─── Demo Annotations ────────────────────────────────────────────────────────

export const DEMO_ANNOTATIONS: AnnotationResponse[] = [
  {
    id: 'demo-ann-1',
    study_id: 'demo-study',
    image_id: 'demo-img-rmlo',
    diagnosis_id: 'demo-dx-1',
    created_by: 'AI',
    status: 'proposed',
    geometry_type: 'bbox',
    coordinates: {
      x: 420,
      y: 780,
      width: 85,
      height: 110,
    },
    finding_type: 'mass',
    birads: '4B',
    suspicion_level: 'moderate',
    ai_confidence: 0.87,
    description: '右乳外上象限边界不清的高密度肿块，大小约8×11mm，中度怀疑恶性。',
    version: 1,
    created_at: '2026-06-15T08:05:00Z',
    updated_at: '2026-06-15T08:05:00Z',
  },
  {
    id: 'demo-ann-2',
    study_id: 'demo-study',
    image_id: 'demo-img-lmlo',
    diagnosis_id: 'demo-dx-1',
    created_by: 'AI',
    status: 'proposed',
    geometry_type: 'bbox',
    coordinates: {
      x: 310,
      y: 920,
      width: 45,
      height: 60,
    },
    finding_type: 'calcification',
    birads: '4A',
    suspicion_level: 'low',
    ai_confidence: 0.72,
    description: '左乳上象限簇状分布的多形性钙化，范围约4×6mm，低度怀疑恶性。',
    version: 1,
    created_at: '2026-06-15T08:05:00Z',
    updated_at: '2026-06-15T08:05:00Z',
  },
]

// ─── Demo Diagnosis ──────────────────────────────────────────────────────────

export const DEMO_DIAGNOSIS: DiagnosisResponse = {
  diagnosis_id: 'demo-dx-1',
  study_id: 'demo-study',
  model_version: 'MammoCoPilot v0.1 (LAS-GAM + DFFDG)',
  status: 'completed',
  stage1: {
    risk: '中度风险',
    confidence: 0.834,
    uncertainty: 0.12,
    escalated: true,
    latency_ms: 3200,
    per_view_scores: {
      'L-CC': 0.312,
      'R-CC': 0.745,
      'L-MLO': 0.423,
      'R-MLO': 0.812,
    },
  },
  stage2: {
    malignancy_score: 0.762,
    birads_overall: '4B',
    fusion_prob: 0.762,
    global_prob: 0.721,
    local_prob: 0.798,
    cam_prob: 0.734,
    latency_ms: 5800,
  },
  lesions: [
    {
      id: 'demo-lesion-1',
      view: 'R-MLO',
      bbox: { x: 420, y: 780, w: 85, h: 110 },
      type: 'mass',
      birads: '4B',
      suspicion: 'moderate',
      confidence: 0.87,
      freq_anomaly_band: 'HF',
      description: '右乳外上象限边界不清的高密度肿块',
    },
    {
      id: 'demo-lesion-2',
      view: 'L-MLO',
      bbox: { x: 310, y: 920, w: 45, h: 60 },
      type: 'calcification',
      birads: '4A',
      suspicion: 'low',
      confidence: 0.72,
      freq_anomaly_band: 'HF',
      description: '左乳上象限簇状分布的多形性钙化',
    },
  ],
  contralateral_comparison: {
    asymmetry_score: 0.683,
    findings:
      '右侧乳腺外上象限发现边界不清的肿块，左侧对应区域未见对称性改变。双侧乳腺实质密度不对称，右侧较左侧致密。',
  },
  per_view_dffdg_scores: {
    'L-CC': 0.312,
    'R-CC': 0.745,
    'L-MLO': 0.423,
    'R-MLO': 0.812,
  },
  ssim_patch_scores: [0.88, 0.79, 0.84, 0.76, 0.71, 0.82, 0.85, 0.78],
  cam_heatmap_url: null,
}

// ─── Demo Study ──────────────────────────────────────────────────────────────

export const DEMO_STUDY: StudyDetailResponse = {
  id: 'demo-study',
  patient_id: 'DEMO-2026-0001',
  study_date: '2026-06-15',
  modality: 'MG',
  description: '双侧乳腺钼靶检查 - 演示病例',
  status: 'diagnosed',
  clinical_info: {
    age: 52,
    symptoms: '常规筛查',
    breast_density: 'c',
    history: '无乳腺癌病史',
    family_history: '母亲60岁确诊乳腺癌',
  },
  stage1_risk: '中度风险',
  birads_overall: '4B',
  malignancy_score: 0.762,
  created_at: '2026-06-15T08:00:00Z',
  updated_at: '2026-06-15T08:10:00Z',
  images: DEMO_IMAGES,
  diagnosis: DEMO_DIAGNOSIS,
  annotations: DEMO_ANNOTATIONS,
}

// ─── Demo Conversations ──────────────────────────────────────────────────────

export const DEMO_CONVERSATIONS: ConversationSession[] = [
  {
    session_id: 'demo-session-1',
    study_id: 'demo-study',
    messages: [
      {
        id: 'demo-msg-1',
        role: 'user',
        content: '这个检查的总体情况怎么样？',
        created_at: '2026-06-15T08:06:00Z',
      },
      {
        id: 'demo-msg-2',
        role: 'agent',
        content:
          '根据AI分析，该患者双侧乳腺摄影已完成评估。**总体评估：BI-RADS 4B（中度怀疑恶性）**，恶性分数 0.762。\n\n### 主要发现\n- **右乳外上象限**：边界不清的高密度肿块（8×11mm），中度可疑\n- **左乳上象限**：簇状分布的多形性钙化（4×6mm），低度可疑\n\n### 对称性分析\n右侧乳腺较左侧致密，不对称分数 0.683，右侧外上象限区域不对称性显著。\n\n### 建议\n- 建议进行右乳肿块穿刺活检\n- 左乳钙化建议短期随访（6个月）\n- 建议加做超声检查进一步评估',
        actions_taken: {
          tools: [
            { tool: 'search_knowledge_base', args: { query: 'BI-RADS 4B 管理指南' }, status: 'success' },
            { tool: 'get_diagnosis_summary', args: { study_id: 'demo-study' }, status: 'success' },
          ],
        },
        created_at: '2026-06-15T08:06:05Z',
      },
      {
        id: 'demo-msg-3',
        role: 'user',
        content: '可以解释一下右乳肿块的BERT评分吗？',
        created_at: '2026-06-15T08:07:00Z',
      },
      {
        id: 'demo-msg-4',
        role: 'agent',
        content:
          '右乳肿块的描述符合 **BI-RADS 4B** 类别，以下是详细的BERT（乳腺影像报告和数据系统）评估：\n\n**B - 形态（Shape）**: 不规则 — ⚠ 可疑特征\n**E - 边缘（Margin）**: 边界不清 — ⚠ 高度可疑特征\n**R - 密度（Density）**: 高密度 — ⚠ 可疑特征\n**T - 大小（Size）**: 8×11mm\n\n综合以上特征，该恶性评分 0.87，属于中度怀疑恶性（BI-RADS 4B），建议穿刺活检。\n\n> 📊 知识库参考：《BI-RADS第五版》指出，边界不清的不规则高密度肿块恶性阳性预测值（PPV）约为31-40%。',
        actions_taken: {
          tools: [
            { tool: 'search_knowledge_base', args: { query: 'BI-RADS 4B mass margin irregular' }, status: 'success' },
            { tool: 'get_lesion_detail', args: { study_id: 'demo-study', lesion_id: 'demo-lesion-1' }, status: 'success' },
            { tool: 'measure_lesion', args: { study_id: 'demo-study', lesion_id: 'demo-lesion-1' }, status: 'success' },
          ],
        },
        created_at: '2026-06-15T08:07:08Z',
      },
      {
        id: 'demo-msg-5',
        role: 'user',
        content: '对比双侧的对称性分析结果如何？',
        created_at: '2026-06-15T08:08:00Z',
      },
      {
        id: 'demo-msg-6',
        role: 'agent',
        content:
          '双侧乳腺对称性分析显示：\n\n**不对称分数：0.683**（范围0-1，>0.5视为显著不对称）\n\n**各视图分析：**\n| 视图 | 筛查分数 |\n|------|---------|\n| L-CC | 0.312 |\n| R-CC | 0.745 ⚠ |\n| L-MLO | 0.423 |\n| R-MLO | 0.812 ⚠ |\n\n右侧乳腺两个视图（CC和MLO）均显示出较高的不对称性，与外上象限肿块位置一致。左侧乳腺未见明显不对称性改变。\n\n**结论：** 不对称性集中在右侧乳腺外上象限，与已标注肿块位置吻合。',
        actions_taken: {
          tools: [
            { tool: 'compare_views', args: { study_id: 'demo-study', view1: 'R-CC', view2: 'L-CC' }, status: 'success' },
            { tool: 'compare_views', args: { study_id: 'demo-study', view1: 'R-MLO', view2: 'L-MLO' }, status: 'success' },
          ],
        },
        created_at: '2026-06-15T08:08:12Z',
      },
      {
        id: 'demo-msg-7',
        role: 'user',
        content: '请生成一份BI-RADS结构化报告',
        created_at: '2026-06-15T08:09:00Z',
      },
      {
        id: 'demo-msg-8',
        role: 'agent',
        content:
          '已为您整理好BI-RADS结构化报告草稿，请查看右侧"报告"面板中的完整内容。\n\n**报告概要：**\n- 检查类型：双侧乳腺钼靶\n- BI-RADS总体：4B（中度怀疑恶性）\n- 主要发现：右乳外上象限肿块（8×11mm）+ 左乳上象限钙化（4×6mm）\n- 建议：右乳穿刺活检 + 左乳6个月随访\n\n如需调整报告内容，可在报告面板中编辑或让我修改。',
        actions_taken: {
          tools: [
            { tool: 'generate_report', args: { study_id: 'demo-study', audience: 'radiologist' }, status: 'success' },
          ],
        },
        created_at: '2026-06-15T08:09:15Z',
      },
    ],
  },
]

// ─── Demo Report ─────────────────────────────────────────────────────────────

export const DEMO_REPORT: ReportResponse = {
  id: 'demo-report-1',
  study_id: 'demo-study',
  diagnosis_id: 'demo-dx-1',
  version: 1,
  status: 'draft',
  content: `# BI-RADS 结构化报告

## 患者信息
| 项目 | 内容 |
|------|------|
| 患者编号 | DEMO-2026-0001 |
| 年龄 | 52岁 |
| 检查日期 | 2026-06-15 |
| 检查类型 | 双侧乳腺钼靶（全视野数字化乳腺摄影） |
| 临床指征 | 常规筛查（母亲乳腺癌病史） |

## 乳腺实质密度
**ACR BI-RADS 密度分类：c类（不均匀致密型）**
- 可能降低病灶检测灵敏度
- 建议结合超声等补充检查

## 影像所见

### 右侧乳腺
- **外上象限**见一边界不清的高密度肿块，大小约**8×11mm**
- 形态：不规则
- 边缘：模糊/浸润
- 密度：高密度
- 未见典型恶性钙化
- 皮肤及乳头未见异常

### 左侧乳腺
- **上象限**见一簇状分布的多形性钙化，范围约**4×6mm**
- 钙化形态：多形性（颗粒点状）
- 分布：簇状分布
- 未见明确肿块或结构扭曲
- 皮肤及乳头未见异常

### 双侧乳腺
- 双侧乳腺实质密度不对称（右侧较致密）
- 不对称性主要集中在右侧外上象限区域

## BI-RADS 分类
### 总体评估：**BI-RADS 4B — 中度怀疑恶性**
- 恶性概率估计：31-40%
- 建议：穿刺活检病理学检查

### 右侧乳腺病灶：BI-RADS 4B
- 右侧外上象限肿块，边界不清，高度可疑
- 建议超声引导下空心针穿刺活检

### 左侧乳腺病灶：BI-RADS 4A
- 左侧上象限簇状钙化，低度可疑
- 建议短期随访（6个月复查）

## AI辅助分析

| 参数 | 值 |
|------|-----|
| LAS-GAM 恶性分数 | 0.762 |
| DFFDG 最大视图分数 | 0.812 (R-MLO) |
| 不对称性分数 | 0.683 |
| 模型版本 | MammoCoPilot v0.1 |

## 建议
1. **右乳外上象限肿块** → 建议超声引导下**穿刺活检**进行病理学确认
2. **左乳上象限钙化** → 建议**6个月短期随访**复查
3. 建议补充**双侧乳腺超声**检查
4. 如活检结果为恶性，建议外科会诊制定治疗方案`,
  created_at: '2026-06-15T08:10:00Z',
  updated_at: '2026-06-15T08:10:00Z',
}

// ─── Demo Study List Items ───────────────────────────────────────────────────

import type { StudyListItem } from '@/types/api'

export const DEMO_STUDY_LIST: StudyListItem[] = [
  {
    id: 'demo-study',
    patient_code: 'DEMO-2026-0001',
    study_date: '2026-06-15',
    status: 'diagnosed',
    stage1_risk: '中度风险',
    birads_overall: '4B',
    created_at: '2026-06-15T08:00:00Z',
  },
]
