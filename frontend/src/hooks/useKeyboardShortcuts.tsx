import { useEffect, useState, useCallback } from 'react'

// ─── Types ───────────────────────────────────────────────────────────────────

export interface KeyboardShortcutActions {
  /** Switch to a specific sidebar tab (0-3 index) */
  setActiveTab: (index: number) => void
  /** Deselect current drawing tool */
  deselectTool: () => void
  /** Toggle heatmap overlay */
  toggleHeatmap: () => void
  /** Reset zoom / W/L on all canvases */
  resetView: () => void
  /** Save report (if in edit mode) */
  saveReport?: () => void
}

export interface ShortcutDef {
  key: string
  ctrl?: boolean
  label: string
  description: string
}

// ─── Shortcut definitions ────────────────────────────────────────────────────

export const SHORTCUTS: ShortcutDef[] = [
  { key: '1', label: '诊断结果', description: '切换到诊断结果标签' },
  { key: '2', label: '标注列表', description: '切换到标注列表标签' },
  { key: '3', label: 'AI 对话', description: '切换到AI对话标签' },
  { key: '4', label: '报告', description: '切换到报告标签' },
  { key: 'Escape', label: '取消工具 / 重置', description: '取消当前工具并重置缩放' },
  { key: ' ', label: '热力图', description: '切换CAM热力图叠加' },
  { key: 's', ctrl: true, label: '保存报告', description: '保存当前报告 (Ctrl+S)' },
  { key: '?', label: '快捷键帮助', description: '显示/隐藏快捷键列表' },
]

// ─── Hook ─────────────────────────────────────────────────────────────────────

export function useKeyboardShortcuts(actions: KeyboardShortcutActions) {
  const [helpVisible, setHelpVisible] = useState(false)

  const toggleHelp = useCallback(() => {
    setHelpVisible((v) => !v)
  }, [])

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      // Don't trigger shortcuts when typing in input/textarea
      const tag = (e.target as HTMLElement)?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') {
        // Allow Esc and Ctrl+S even in inputs
        if (e.key !== 'Escape' && !(e.ctrlKey && e.key === 's') && e.key !== '?') {
          return
        }
      }

      const ctrl = e.ctrlKey || e.metaKey

      // Ctrl+S: save report
      if (ctrl && e.key.toLowerCase() === 's') {
        e.preventDefault()
        if (actions.saveReport) {
          actions.saveReport()
        }
        return
      }

      // Number keys: switch tabs (1-4)
      if (!ctrl && ['1', '2', '3', '4'].includes(e.key)) {
        e.preventDefault()
        actions.setActiveTab(parseInt(e.key) - 1)
        return
      }

      // Escape: deselect tool and reset zoom
      if (e.key === 'Escape') {
        e.preventDefault()
        actions.deselectTool()
        actions.resetView()
        return
      }

      // Space: toggle heatmap
      if (e.key === ' ' || e.key === 'Spacebar') {
        e.preventDefault()
        actions.toggleHeatmap()
        return
      }

      // ? : toggle help
      if (e.key === '?') {
        toggleHelp()
        return
      }
    }

    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [actions, toggleHelp])

  return { helpVisible, setHelpVisible, toggleHelp }
}

// ─── Help Modal Component ────────────────────────────────────────────────────

export function KeyboardShortcutsModal({
  visible,
  onClose,
}: {
  visible: boolean
  onClose: () => void
}) {
  useEffect(() => {
    if (!visible) return
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [visible, onClose])

  if (!visible) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="animate-scale-in mx-4 w-full max-w-md rounded-xl border border-default bg-secondary p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-base font-bold text-primary">键盘快捷键</h2>
          <button
            onClick={onClose}
            className="rounded-md p-1 text-muted transition-colors hover:bg-tertiary hover:text-primary"
          >
            <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M6 18L18 6M6 6l12 12"
              />
            </svg>
          </button>
        </div>

        <div className="space-y-1">
          {SHORTCUTS.map((shortcut) => (
            <div
              key={shortcut.key + (shortcut.ctrl ? '-ctrl' : '')}
              className="flex items-center justify-between rounded-md px-2 py-2 hover:bg-tertiary"
            >
              <div>
                <span className="text-sm text-primary">{shortcut.label}</span>
                <p className="text-xs text-muted">{shortcut.description}</p>
              </div>
              <kbd className="ml-3 inline-flex items-center gap-0.5 rounded-md border border-default bg-tertiary px-2 py-0.5 text-xs font-medium text-secondary shadow-sm">
                {shortcut.ctrl && (
                  <>
                    <span>Ctrl</span>
                    <span>+</span>
                  </>
                )}
                <span>
                  {shortcut.key === ' ' ? 'Space' : shortcut.key === 'Escape' ? 'Esc' : shortcut.key}
                </span>
              </kbd>
            </div>
          ))}
        </div>

        <p className="mt-4 text-center text-xs text-muted">按 ? 或 Esc 关闭此面板</p>
      </div>
    </div>
  )
}
