import { useState, useEffect, useCallback } from 'react'
import { Routes, Route, Navigate, useNavigate } from 'react-router-dom'
import Layout from '@/components/Layout.tsx'
import StudyList from '@/pages/StudyList.tsx'
import StudyViewer from '@/pages/StudyViewer.tsx'
import UploadStudy from '@/pages/UploadStudy.tsx'
import DemoBanner from '@/components/DemoBanner.tsx'
import GuidedTour from '@/components/GuidedTour.tsx'
import { useStudyStore } from '@/store/studyStore'
import type { TourStep } from '@/components/GuidedTour.tsx'

// ─── Loading ─────────────────────────────────────────────────────────────────

function LoadingFallback() {
  return (
    <div className="flex items-center justify-center h-64">
      <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600" />
      <span className="ml-3 text-secondary">加载中...</span>
    </div>
  )
}

// ─── Tour Steps ──────────────────────────────────────────────────────────────

const TOUR_STEPS: TourStep[] = [
  {
    target: 'center',
    title: '欢迎使用 MammoCoPilot',
    icon: '👋',
    description:
      '欢迎来到 MammoCoPilot — AI 辅助乳腺钼靶阅片工作站！本演示将带您了解 AI 辅助诊断的完整工作流程。点击"下一步"开始体验。',
  },
  {
    target: '[data-tour="study-table"]',
    title: '检查列表',
    icon: '📋',
    description:
      '这是检查列表页面，您可以查看所有已上传的乳腺钼靶检查。列表中显示了患者编号、检查日期、诊断状态、风险评分和 BI-RADS 分级。点击任意一行即可进入阅片工作站。',
  },
  {
    target: '[data-tour="viewer-grid"]',
    title: '四视图同步阅片',
    icon: '🖼️',
    description:
      '四视图同步显示：L-CC（左乳头尾位）、R-CC（右乳头尾位）、L-MLO（左乳内外斜位）、R-MLO（右乳内外斜位）。支持窗宽窗位调节、滚轮缩放和 Pan 操作，四个视图联动浏览。',
  },
  {
    target: '[data-tour="sidebar"]',
    title: 'AI 诊断结果面板',
    icon: '🤖',
    description:
      '右侧面板集中展示 AI 诊断结果。包含 Stage 1 风险评分、BI-RADS 分级、病灶列表和对称性分析。点击不同标签切换查看诊断详情、标注列表、AI 对话和结构化报告。',
  },
  {
    target: '[data-tour="annotation-tools"]',
    title: 'AI 自动标注系统',
    icon: '✏️',
    description:
      'AI 自动识别并标注疑似病灶，支持矩形、多边形和点标注。医生可确认 AI 标注、驳回不准确的结果，或使用标注工具手动绘制新的病灶区域。所有标注支持二次编辑。',
  },
  {
    target: '[data-tour="heatmap-toggle"]',
    title: 'CAM 热力图',
    icon: '🔥',
    description:
      'CAM（类激活映射）热力图可视化展示 AI 模型关注的区域。支持调整热力图透明度、选择色图方案（jet/viridis/hot 等）、设置置信度阈值和 ROI 标记。热力图帮助理解 AI 的决策依据。',
  },
  {
    target: '[data-tour="chat-tab"]',
    title: 'AI 对话助手',
    icon: '💬',
    description:
      '与 AI 阅片助手对话，获取诊断解读、BI-RADS 解释、医学知识库查询等支持。AI 可调用知识库搜索、病灶详情查看、对比分析等功能工具，提供专业的影像学解读建议。',
  },
  {
    target: '[data-tour="report-tab"]',
    title: '生成 BI-RADS 结构化报告',
    icon: '📄',
    description:
      '自动生成 BI-RADS 结构化报告，支持草稿→审阅→签发完整工作流。报告包含患者信息、影像所见、BI-RADS 分级、AI 辅助分析结果和建议。支持编辑、打印和导出 PDF。',
  },
]

// ─── App ─────────────────────────────────────────────────────────────────────

export default function App() {
  const navigate = useNavigate()
  const isDemoMode = useStudyStore((s) => s.isDemoMode)
  const setDemoMode = useStudyStore((s) => s.setDemoMode)
  const [showTour, setShowTour] = useState(false)

  // ── Restore demo mode from localStorage on mount ──
  useEffect(() => {
    const stored = localStorage.getItem('mammocopilot-demo-mode')
    if (stored === 'true') {
      setDemoMode(true)
    }
  }, [setDemoMode])

  // ── Start demo from StudyList ──
  const startDemo = useCallback(() => {
    setDemoMode(true)
    localStorage.setItem('mammocopilot-demo-mode', 'true')
    setShowTour(true)
  }, [setDemoMode])

  // ── Handle tour step changes (e.g. navigate to study viewer) ──
  const handleTourStepChange = useCallback(
    (stepIndex: number) => {
      // Step 2 → 3: navigate from StudyList to demo study viewer
      if (stepIndex === 2) {
        navigate('/studies/demo-study')
      }
    },
    [navigate],
  )

  const handleTourComplete = useCallback(() => {
    setShowTour(false)
  }, [])

  const handleTourSkip = useCallback(() => {
    setShowTour(false)
  }, [])

  return (
    <>
      <Routes>
        <Route
          element={<Layout demoBanner={isDemoMode ? <DemoBanner /> : null} />}
        >
          <Route path="/" element={<Navigate to="/studies" replace />} />
          <Route
            path="/studies"
            element={<StudyList onStartDemo={startDemo} />}
          />
          <Route path="/studies/:studyId" element={<StudyViewer />} />
          <Route path="/upload" element={<UploadStudy />} />
        </Route>
      </Routes>

      {/* Guided Tour overlay */}
      {showTour && (
        <GuidedTour
          steps={TOUR_STEPS}
          onComplete={handleTourComplete}
          onSkip={handleTourSkip}
          onStepChange={handleTourStepChange}
        />
      )}
    </>
  )
}
