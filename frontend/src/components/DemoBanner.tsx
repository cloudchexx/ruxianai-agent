import { useCallback } from 'react'
import { useStudyStore } from '@/store/studyStore'
import { useNavigate } from 'react-router-dom'

/**
 * Fixed banner displayed below the nav when demo mode is active.
 * Persists across all pages via localStorage.
 */
export default function DemoBanner() {
  const navigate = useNavigate()
  const setDemoMode = useStudyStore((s) => s.setDemoMode)

  const handleExit = useCallback(() => {
    setDemoMode(false)
    localStorage.removeItem('mammocopilot-demo-mode')
    navigate('/studies')
  }, [setDemoMode, navigate])

  return (
    <div
      className="relative flex items-center justify-between px-6 py-2 text-sm font-medium text-white"
      style={{
        background: 'linear-gradient(90deg, #6366f1, #8b5cf6, #a855f7)',
      }}
    >
      <div className="flex items-center gap-3">
        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-white/20 text-xs">
          🔬
        </span>
        <span>
          演示模式 — 正在展示 AI 辅助乳腺钼靶阅片工作流程
        </span>
      </div>
      <div className="flex items-center gap-3">
        <span className="hidden text-xs text-white/70 sm:inline">
          所有数据均为演示用途
        </span>
        <button
          onClick={handleExit}
          className="rounded-md bg-white/20 px-3 py-1 text-xs font-medium text-white transition-colors hover:bg-white/30 active:bg-white/40"
        >
          退出演示
        </button>
      </div>
    </div>
  )
}
