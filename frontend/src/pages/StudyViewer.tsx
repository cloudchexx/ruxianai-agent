import React, { useEffect, useState, useCallback, useRef, useMemo } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useQueries } from '@tanstack/react-query'
import { useStudyStore } from '@/store/studyStore.ts'
import { useWebSocket } from '@/hooks/useWebSocket.ts'
import {
  useKeyboardShortcuts,
  KeyboardShortcutsModal,
} from '@/hooks/useKeyboardShortcuts.tsx'
import { getCamData } from '@/api/images.ts'
import StatusBadge from '@/components/StatusBadge.tsx'
import ViewerGrid from '@/components/viewer/ViewerGrid.tsx'
import ToolSelector from '@/components/tools/ToolSelector.tsx'
import { triggerDiagnosis } from '@/api/diagnosis.ts'
import { createAnnotation, updateAnnotationStatus } from '@/api/annotations.ts'
import { clsx } from 'clsx'
import type { AnnotationResponse, CamDataResponse } from '@/types/api.ts'
import ChatPanel from '@/components/chat/ChatPanel'
import ReportPanel from '@/components/report/ReportPanel'
import {
  DEMO_CONVERSATIONS,
  DEMO_REPORT,
} from '@/utils/demoData'

// ─── Error Boundary ──────────────────────────────────────────────────────────

class ViewerErrorBoundary extends React.Component<
  { children: React.ReactNode },
  { hasError: boolean; error: Error | null }
> {
  constructor(props: { children: React.ReactNode }) {
    super(props)
    this.state = { hasError: false, error: null }
  }

  static getDerivedStateFromError(error: Error) {
    return { hasError: true, error }
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex flex-col items-center justify-center h-full text-danger">
          <p className="text-lg font-medium">查看器加载失败</p>
          <p className="mt-2 text-sm text-secondary">
            {this.state.error?.message ?? '未知错误'}
          </p>
          <Link
            to="/studies"
            className="mt-4 rounded-md bg-blue-600 px-4 py-2 text-sm text-white hover:bg-blue-700"
          >
            返回检查列表
          </Link>
        </div>
      )
    }
    return this.props.children
  }
}

// ─── Diagnosis Panel ─────────────────────────────────────────────────────────

function DiagnosisPanel() {
  const diagnosis = useStudyStore((s) => s.diagnosis)
  const study = useStudyStore((s) => s.study)
  const currentStudyId = useStudyStore((s) => s.currentStudyId)
  const [triggering, setTriggering] = useState(false)
  const [triggerError, setTriggerError] = useState<string | null>(null)

  const handleTriggerDiagnosis = async () => {
    if (!currentStudyId) return
    setTriggering(true)
    setTriggerError(null)
    try {
      await triggerDiagnosis(currentStudyId)
    } catch (err) {
      setTriggerError(err instanceof Error ? err.message : '触发诊断失败')
    } finally {
      setTriggering(false)
    }
  }

  const status = study?.status ?? 'uploaded'
  const canDiagnose = status === 'uploaded' || status === 'screening'

  return (
    <div className="space-y-4">
      <h3 className="text-sm font-semibold text-primary">AI 诊断结果</h3>

      {(!diagnosis || diagnosis.status === 'pending') && canDiagnose && (
        <div className="rounded-lg border border-accent bg-accent p-4">
          <p className="text-sm text-accent">
            {diagnosis?.status === 'running'
              ? 'AI诊断进行中...'
              : '点击下方按钮启动AI诊断'}
          </p>
          <button
            onClick={handleTriggerDiagnosis}
            disabled={triggering}
            className={clsx(
              'mt-3 rounded-md px-4 py-2 text-sm font-medium text-white',
              triggering
                ? 'bg-blue-300 cursor-not-allowed dark:bg-blue-800'
                : 'bg-blue-600 hover:bg-blue-700',
            )}
          >
            {triggering ? '正在启动...' : '启动AI诊断'}
          </button>
          {triggerError && (
            <p className="mt-2 text-xs text-danger">{triggerError}</p>
          )}
        </div>
      )}

      {diagnosis?.status === 'running' && (
        <div className="flex items-center gap-2 rounded-lg bg-warning p-3">
          <div className="h-4 w-4 animate-spin rounded-full border-2 border-[var(--warning-border)] border-t-transparent" />
          <span className="text-sm text-warning">AI诊断中，请稍候...</span>
        </div>
      )}

      {diagnosis?.status === 'completed' && (
        <div className="animate-stagger space-y-3">
          {diagnosis.stage1 && (
            <div className="rounded-lg bg-success p-3">
              <div className="flex items-center justify-between">
                <span className="text-sm text-secondary">Stage 1 风险</span>
                <span className="text-sm font-semibold text-primary">
                  {diagnosis.stage1.risk}
                </span>
              </div>
              <div className="mt-1 flex items-center justify-between text-xs text-muted">
                <span>置信度</span>
                <span>{(diagnosis.stage1.confidence * 100).toFixed(1)}%</span>
              </div>
              {diagnosis.stage1.escalated && (
                <div className="mt-1 text-xs font-medium text-warning">
                  ⚠ 已升级至 Stage 2
                </div>
              )}
            </div>
          )}

          {diagnosis.stage2 && (
            <div className="rounded-lg border border-default p-3">
              <div className="flex items-center justify-between">
                <span className="text-sm text-secondary">BI-RADS 总体</span>
                <span
                  className={clsx(
                    'inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium',
                    (() => {
                      const n = parseInt(diagnosis.stage2.birads_overall)
                      return n <= 2
                        ? 'bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300'
                        : n <= 4
                          ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'
                          : 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300'
                    })(),
                  )}
                >
                  BI-RADS {diagnosis.stage2.birads_overall}
                </span>
              </div>
              <div className="mt-1 flex items-center justify-between text-xs text-muted">
                <span>恶性分数</span>
                <span>{diagnosis.stage2.malignancy_score.toFixed(3)}</span>
              </div>
            </div>
          )}

          {diagnosis.lesions && diagnosis.lesions.length > 0 && (
            <div>
              <h4 className="mb-2 text-xs font-medium text-muted uppercase">
                病灶 ({diagnosis.lesions.length})
              </h4>
              <div className="space-y-2">
                {diagnosis.lesions.map((lesion) => (
                  <div
                    key={lesion.id}
                    className="rounded-lg border border-default p-2.5"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-medium text-primary">
                        {lesion.view}
                      </span>
                      <span
                        className={clsx(
                          'rounded-full px-1.5 py-0.5 text-xs',
                          lesion.suspicion === 'high'
                            ? 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300'
                            : lesion.suspicion === 'moderate'
                              ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'
                              : 'bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300',
                        )}
                      >
                        {lesion.suspicion === 'low'
                          ? '低度可疑'
                          : lesion.suspicion === 'moderate'
                            ? '中度可疑'
                            : '高度可疑'}
                      </span>
                    </div>
                    <div className="mt-1 text-xs text-secondary">
                      类型: {lesion.type} | 置信度:{' '}
                      {(lesion.confidence * 100).toFixed(0)}%
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {diagnosis.contralateral_comparison && (
            <div className="rounded-lg border border-default p-3">
              <h4 className="mb-1 text-xs font-medium text-muted uppercase">
                对称性分析
              </h4>
              <div className="flex items-center justify-between text-sm">
                <span className="text-secondary">不对称分数</span>
                <span className="font-semibold text-primary">
                  {diagnosis.contralateral_comparison.asymmetry_score.toFixed(3)}
                </span>
              </div>
              {diagnosis.contralateral_comparison.findings && (
                <p className="mt-1 text-xs text-secondary">
                  {diagnosis.contralateral_comparison.findings}
                </p>
              )}
            </div>
          )}
        </div>
      )}

      {diagnosis?.status === 'failed' && (
        <div className="rounded-lg border border-danger bg-danger p-4 text-sm text-danger">
          AI诊断失败，请重试或联系管理员
        </div>
      )}
    </div>
  )
}

// ─── Annotations Panel ───────────────────────────────────────────────────────

function AnnotationsPanel() {
  const annotations = useStudyStore((s) => s.annotations)
  const selectedId = useStudyStore((s) => s.selectedAnnotationId)
  const selectAnnotation = useStudyStore((s) => s.selectAnnotation)
  const [activeTab, setActiveTab] = useState<'list' | 'detail'>('list')
  const selectedAnnotation = annotations.find((a) => a.id === selectedId)

  if (annotations.length === 0) {
    return (
      <div className="py-8 text-center text-sm text-muted">
        暂无标注数据
      </div>
    )
  }

  if (activeTab === 'detail' && selectedAnnotation) {
    return (
      <div className="space-y-3">
        <button
          onClick={() => setActiveTab('list')}
          className="flex items-center gap-1 text-xs text-accent hover:text-[var(--accent-text)]"
        >
          <svg className="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
          </svg>
          返回列表
        </button>
        <AnnotationDetail annotation={selectedAnnotation} />
      </div>
    )
  }

  return (
    <div className="space-y-2">
      {annotations.map((ann) => (
        <button
          key={ann.id}
          onClick={() => {
            selectAnnotation(ann.id)
            setActiveTab('detail')
          }}
          className={clsx(
            'w-full rounded-lg border p-2.5 text-left transition-colors',
            ann.id === selectedId
              ? 'border-[var(--accent-border)] bg-accent'
              : 'border-default hover:bg-tertiary',
          )}
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-primary">
              {ann.finding_type ?? '未分类'}
            </span>
            <StatusBadge status={ann.status ?? 'proposed'} kind="annotation" />
          </div>
          <div className="mt-1 text-xs text-secondary">
            {ann.geometry_type ?? '-'}
          </div>
        </button>
      ))}
    </div>
  )
}

function AnnotationDetail({ annotation }: { annotation: AnnotationResponse }) {
  const [updating, setUpdating] = useState(false)
  const updateAnnotation = useStudyStore((s) => s.updateAnnotation)

  const handleConfirm = useCallback(async () => {
    setUpdating(true)
    try {
      const updated = await updateAnnotationStatus(annotation.id, 'confirmed')
      updateAnnotation(annotation.id, updated)
    } catch (err) {
      console.error('确认标注失败:', err)
    } finally {
      setUpdating(false)
    }
  }, [annotation.id, updateAnnotation])

  const handleReject = useCallback(async () => {
    setUpdating(true)
    try {
      const updated = await updateAnnotationStatus(annotation.id, 'rejected')
      updateAnnotation(annotation.id, updated)
    } catch (err) {
      console.error('驳回标注失败:', err)
    } finally {
      setUpdating(false)
    }
  }, [annotation.id, updateAnnotation])

  return (
    <div className="space-y-2 text-sm">
      <div className="flex items-center justify-between">
        <span className="text-secondary">状态</span>
        <StatusBadge status={annotation.status ?? 'proposed'} kind="annotation" />
      </div>
      <div className="flex items-center justify-between">
        <span className="text-secondary">类型</span>
        <span className="font-medium text-primary">{annotation.finding_type ?? '-'}</span>
      </div>
      <div className="flex items-center justify-between">
        <span className="text-secondary">几何</span>
        <span className="font-medium text-primary">{annotation.geometry_type}</span>
      </div>
      {annotation.birads != null && (
        <div className="flex items-center justify-between">
          <span className="text-secondary">BI-RADS</span>
          <span className="font-medium text-primary">{annotation.birads}</span>
        </div>
      )}
      {annotation.suspicion_level && (
        <div className="flex items-center justify-between">
          <span className="text-secondary">可疑程度</span>
          <span className="font-medium text-primary">{annotation.suspicion_level}</span>
        </div>
      )}
      {annotation.ai_confidence != null && (
        <div className="flex items-center justify-between">
          <span className="text-secondary">AI置信度</span>
          <span className="font-medium text-primary">
            {(annotation.ai_confidence * 100).toFixed(0)}%
          </span>
        </div>
      )}
      {annotation.description && (
        <div>
          <span className="text-secondary">描述</span>
          <p className="mt-0.5 text-primary">{annotation.description}</p>
        </div>
      )}
      <div className="flex items-center justify-between">
        <span className="text-secondary">创建时间</span>
        <span className="text-xs text-muted">
          {annotation.created_at ? new Date(annotation.created_at).toLocaleString('zh-CN') : '-'}
        </span>
      </div>

      {annotation.status === 'proposed' && (
        <div className="flex gap-2 pt-2">
          <button
            onClick={handleConfirm}
            disabled={updating}
            className="flex-1 rounded-md bg-green-600 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-green-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {updating ? '提交中...' : '✓ 确认'}
          </button>
          <button
            onClick={handleReject}
            disabled={updating}
            className="flex-1 rounded-md bg-red-600 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-red-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {updating ? '提交中...' : '✗ 驳回'}
          </button>
        </div>
      )}
    </div>
  )
}

// ─── Demo Chat Content ───────────────────────────────────────────────────────

function DemoChatContent() {
  const session = DEMO_CONVERSATIONS[0]
  const messages = session?.messages ?? []
  const messagesEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-default pb-3">
        <h3 className="text-sm font-semibold text-primary">AI 阅片助手</h3>
        <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-700 dark:bg-amber-900/40 dark:text-amber-300">
          演示
        </span>
      </div>

      <div className="mt-3 flex-1 overflow-y-auto space-y-3">
        {messages.map((msg) => {
          const isUser = msg.role === 'user'
          const isAgent = msg.role === 'agent'
          return (
            <div
              key={msg.id}
              className={clsx(
                'flex animate-message-in',
                isUser ? 'justify-end' : 'justify-start',
              )}
            >
              <div
                className={clsx(
                  'max-w-[85%] rounded-lg px-3 py-2',
                  isUser && 'bg-blue-500 text-white',
                  isAgent && 'bg-tertiary text-primary',
                )}
              >
                <p className={clsx('text-sm', isUser ? 'whitespace-pre-wrap' : '')}>
                  {msg.content}
                </p>
              </div>
            </div>
          )
        })}
        <div ref={messagesEndRef} />
      </div>

      <div className="mt-3 shrink-0">
        <div className="flex items-end gap-2 rounded-lg border border-default bg-secondary p-2 opacity-60">
          <textarea
            disabled
            rows={1}
            placeholder="演示模式 — 对话已锁定"
            className="flex-1 resize-none border-0 bg-transparent text-sm text-primary placeholder:text-muted focus:outline-none"
          />
          <button
            disabled
            className="flex shrink-0 items-center gap-1 rounded-md bg-tertiary px-3 py-1.5 text-xs font-medium text-muted cursor-not-allowed"
          >
            发送
          </button>
        </div>
        <p className="mt-1 text-xs text-muted">演示模式 — AI对话内容为预设示例</p>
      </div>
    </div>
  )
}

// ─── Demo Report Content ─────────────────────────────────────────────────────

function DemoReportContent() {
  const report = DEMO_REPORT
  const lines = (report.content ?? '').split('\n')

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-default pb-3">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-semibold text-primary">BI-RADS 报告</h3>
          <span className="inline-flex items-center rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-700 dark:bg-amber-900/40 dark:text-amber-300">
            草稿
          </span>
          <span className="rounded-full bg-indigo-100 px-2 py-0.5 text-xs font-medium text-indigo-700 dark:bg-indigo-900/40 dark:text-indigo-300">
            演示
          </span>
        </div>
      </div>

      <div className="mt-3 flex-1 overflow-y-auto">
        <div className="rounded-lg border border-default bg-secondary p-4">
          {lines.map((line, i) => {
            const trimmed = line.trim()
            if (trimmed.startsWith('# ')) {
              return (
                <h1 key={i} className="mt-3 mb-2 text-lg font-bold text-primary">
                  {trimmed.slice(2)}
                </h1>
              )
            }
            if (trimmed.startsWith('## ')) {
              return (
                <h2 key={i} className="mt-4 mb-1.5 text-base font-bold text-primary">
                  {trimmed.slice(3)}
                </h2>
              )
            }
            if (trimmed.startsWith('### ')) {
              return (
                <h3 key={i} className="mt-3 mb-1 text-sm font-semibold text-primary">
                  {trimmed.slice(4)}
                </h3>
              )
            }
            if (trimmed.startsWith('- ')) {
              return (
                <li key={i} className="ml-4 text-sm text-secondary list-disc">
                  {trimmed.slice(2)}
                </li>
              )
            }
            if (trimmed.startsWith('|')) {
              // Simple table rendering
              const isHeader = lines[i + 1]?.trim().startsWith('|---')
              return (
                <p key={i} className={clsx('text-sm', isHeader ? 'font-semibold text-primary' : 'text-secondary')}>
                  {trimmed}
                </p>
              )
            }
            if (trimmed === '') {
              return <div key={i} className="h-2" />
            }
            return (
              <p key={i} className="mb-1.5 text-sm text-secondary leading-relaxed">
                {trimmed}
              </p>
            )
          })}
        </div>
      </div>
    </div>
  )
}

// ─── Demo Viewer Grid ────────────────────────────────────────────────────────

const VIEW_LABELS = [
  { view: 'L-CC', label: 'L-CC — 左乳头尾位', gradient: 'from-blue-400 to-blue-600' },
  { view: 'R-CC', label: 'R-CC — 右乳头尾位', gradient: 'from-purple-400 to-purple-600' },
  { view: 'L-MLO', label: 'L-MLO — 左乳内外斜位', gradient: 'from-teal-400 to-teal-600' },
  { view: 'R-MLO', label: 'R-MLO — 右乳内外斜位', gradient: 'from-rose-400 to-rose-600' },
]

function DemoViewerGrid() {
  return (
    <div
      data-tour="viewer-grid"
      className="relative grid grid-cols-1 gap-4 sm:grid-cols-2"
    >
      {VIEW_LABELS.map((v) => (
        <div key={v.view} className="relative flex flex-col">
          <div className="mb-1 flex items-center justify-between">
            <span className="text-xs font-semibold text-secondary">{v.label}</span>
          </div>
          <div
            className={clsx(
              'flex flex-1 items-center justify-center rounded-lg bg-gradient-to-br p-6',
              v.gradient,
            )}
            style={{ minHeight: 300 }}
          >
            <div className="text-center text-white">
              <svg
                className="mx-auto mb-3 h-16 w-16 opacity-60"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeWidth={1}
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z"
                />
              </svg>
              <span className="text-lg font-bold opacity-90">{v.view}</span>
              <p className="mt-1 text-xs opacity-70">演示图像 — 1024 × 2048</p>
            </div>
          </div>
        </div>
      ))}
    </div>
  )
}

// ─── Sidebar Tabs ────────────────────────────────────────────────────────────

type TabKey = 'diagnosis' | 'annotations' | 'chat' | 'report'

const TABS: Array<{ key: TabKey; label: string; tourAttr?: string }> = [
  { key: 'diagnosis', label: '诊断结果' },
  { key: 'annotations', label: '标注列表' },
  { key: 'chat', label: 'AI 对话', tourAttr: 'chat-tab' },
  { key: 'report', label: '报告', tourAttr: 'report-tab' },
]

function Sidebar({
  collapsed,
  onToggle,
  activeTab,
  onTabChange,
  isDemoMode,
}: {
  collapsed: boolean
  onToggle: () => void
  activeTab: TabKey
  onTabChange: (tab: TabKey) => void
  isDemoMode: boolean
}) {
  const annotations = useStudyStore((s) => s.annotations)
  const currentStudyId = useStudyStore((s) => s.currentStudyId)

  return (
    <div
      data-tour="sidebar"
      className={clsx(
        'flex h-full flex-col border-l border-default bg-secondary transition-all duration-300 ease-in-out',
        collapsed ? 'w-0 overflow-hidden border-l-0' : 'w-80',
      )}
    >
      {/* Tab header */}
      <div className="flex shrink-0 border-b border-default">
        {TABS.map((tab) => (
          <button
            key={tab.key}
            data-tour={tab.tourAttr}
            onClick={() => onTabChange(tab.key)}
            className={clsx(
              'flex-1 px-3 py-2.5 text-xs font-medium transition-colors',
              activeTab === tab.key
                ? 'border-b-2 border-blue-600 text-accent'
                : 'text-secondary hover:text-primary',
            )}
          >
            {tab.label}
            {tab.key === 'annotations' && annotations.length > 0 && (
              <span className="ml-1 rounded-full bg-accent px-1.5 py-0.5 text-xs text-accent">
                {annotations.length}
              </span>
            )}
          </button>
        ))}
      </div>

      {/* Tab content */}
      <div className="flex-1 overflow-y-auto p-4">
        <div key={activeTab} className="animate-fade-in">
          {activeTab === 'diagnosis' && <DiagnosisPanel />}
          {activeTab === 'annotations' && <AnnotationsPanel />}
          {activeTab === 'chat' &&
            (isDemoMode ? (
              <DemoChatContent />
            ) : (
              <ChatPanel studyId={currentStudyId ?? ''} />
            ))}
          {activeTab === 'report' &&
            (isDemoMode ? (
              <DemoReportContent />
            ) : (
              <ReportPanel studyId={currentStudyId ?? ''} />
            ))}
        </div>
      </div>
    </div>
  )
}

// ─── Mobile bottom drawer ────────────────────────────────────────────────────

function MobileDrawer({
  open,
  onClose,
  activeTab,
  onTabChange,
  isDemoMode,
}: {
  open: boolean
  onClose: () => void
  activeTab: TabKey
  onTabChange: (tab: TabKey) => void
  isDemoMode: boolean
}) {
  const annotations = useStudyStore((s) => s.annotations)
  const currentStudyId = useStudyStore((s) => s.currentStudyId)

  return (
    <>
      {/* Backdrop */}
      {open && (
        <div
          className="fixed inset-0 z-30 bg-black/30 backdrop-blur-sm lg:hidden"
          onClick={onClose}
        />
      )}

      {/* Drawer */}
      <div
        className={clsx(
          'fixed bottom-0 left-0 right-0 z-40 flex flex-col rounded-t-xl border-t border-default bg-secondary shadow-2xl transition-transform duration-300 ease-in-out lg:hidden',
          open ? 'translate-y-0' : 'translate-y-full',
        )}
        style={{ maxHeight: '60vh' }}
      >
        {/* Handle */}
        <div className="flex shrink-0 items-center justify-center py-2">
          <div className="h-1 w-10 rounded-full bg-inset" />
        </div>

        {/* Tab header */}
        <div className="flex shrink-0 border-b border-default px-2">
          {TABS.map((tab) => (
            <button
              key={tab.key}
              data-tour={tab.tourAttr}
              onClick={() => onTabChange(tab.key)}
              className={clsx(
                'flex-1 px-2 py-2.5 text-xs font-medium transition-colors',
                activeTab === tab.key
                  ? 'border-b-2 border-blue-600 text-accent'
                  : 'text-secondary hover:text-primary',
              )}
            >
              {tab.label}
              {tab.key === 'annotations' && annotations.length > 0 && (
                <span className="ml-1 rounded-full bg-accent px-1.5 py-0.5 text-xs text-accent">
                  {annotations.length}
                </span>
              )}
            </button>
          ))}
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-4">
          <div key={activeTab} className="animate-fade-in">
            {activeTab === 'diagnosis' && <DiagnosisPanel />}
            {activeTab === 'annotations' && <AnnotationsPanel />}
            {activeTab === 'chat' &&
              (isDemoMode ? (
                <DemoChatContent />
              ) : (
                <ChatPanel studyId={currentStudyId ?? ''} />
              ))}
            {activeTab === 'report' &&
              (isDemoMode ? (
                <DemoReportContent />
              ) : (
                <ReportPanel studyId={currentStudyId ?? ''} />
              ))}
          </div>
        </div>
      </div>
    </>
  )
}

// ─── Main Viewer Page ────────────────────────────────────────────────────────

export default function StudyViewer() {
  const { studyId } = useParams<{ studyId: string }>()
  const fetchStudy = useStudyStore((s) => s.fetchStudy)
  const loadDemoStudy = useStudyStore((s) => s.loadDemoStudy)
  const isDemoMode = useStudyStore((s) => s.isDemoMode)
  const reset = useStudyStore((s) => s.reset)
  const study = useStudyStore((s) => s.study)
  const loading = useStudyStore((s) => s.loading)
  const error = useStudyStore((s) => s.error)
  const annotations = useStudyStore((s) => s.annotations)
  const selectedAnnotationId = useStudyStore((s) => s.selectedAnnotationId)
  const selectAnnotation = useStudyStore((s) => s.selectAnnotation)
  const addAnnotation = useStudyStore((s) => s.addAnnotation)
  const activeTool = useStudyStore((s) => s.activeTool)
  const setActiveTool = useStudyStore((s) => s.setActiveTool)
  const showHeatmap = useStudyStore((s) => s.showHeatmap)
  const toggleHeatmap = useStudyStore((s) => s.toggleHeatmap)

  // ── CAM display settings from store ──
  const camOpacity = useStudyStore((s) => s.camOpacity)
  const camColormap = useStudyStore((s) => s.camColormap)
  const camThreshold = useStudyStore((s) => s.camThreshold)
  const camInverted = useStudyStore((s) => s.camInverted)
  const camShowRoi = useStudyStore((s) => s.camShowRoi)
  const camShowSsim = useStudyStore((s) => s.camShowSsim)
  const setCamOpacity = useStudyStore((s) => s.setCamOpacity)
  const setCamColormap = useStudyStore((s) => s.setCamColormap)
  const setCamThreshold = useStudyStore((s) => s.setCamThreshold)
  const setCamInverted = useStudyStore((s) => s.setCamInverted)
  const setCamShowRoi = useStudyStore((s) => s.setCamShowRoi)
  const setCamShowSsim = useStudyStore((s) => s.setCamShowSsim)

  // ── Fetch CAM data for all images when heatmap is active ──
  const imageIds = useMemo(
    () => (study?.images ?? []).map((img) => img.id),
    [study],
  )

  const camQueries = useQueries({
    queries: imageIds.map((id) => ({
      queryKey: ['camData', id],
      queryFn: () => getCamData(id),
      enabled: showHeatmap && !isDemoMode, // Disable CAM fetching in demo mode
      staleTime: 5 * 60 * 1000,
      retry: 1,
    })),
  })

  const camDataMap = useMemo(() => {
    const map: Record<string, CamDataResponse> = {}
    imageIds.forEach((id, idx) => {
      const q = camQueries[idx]
      if (q.data) {
        map[id] = q.data
      }
    })
    return map
  }, [imageIds, camQueries])

  // ── Sidebar state ──
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false)
  const [isMobile, setIsMobile] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth < 1024 : false,
  )
  const [activeTab, setActiveTab] = useState<TabKey>('diagnosis')

  // Responsive detection
  useEffect(() => {
    const check = () => {
      const mobile = window.innerWidth < 1024
      setIsMobile(mobile)
      if (!mobile) {
        setMobileDrawerOpen(false)
      }
    }
    check()
    window.addEventListener('resize', check)
    return () => window.removeEventListener('resize', check)
  }, [])

  // ── Reset signal for ImageCanvas reset ──
  const [resetSignal, setResetSignal] = useState(0)

  // ── Report panel ref for save ──
  const reportSaveRef = useRef<(() => void) | null>(null)

  // ── Keyboard shortcuts ──
  const tabKeys: TabKey[] = ['diagnosis', 'annotations', 'chat', 'report']
  const { helpVisible, setHelpVisible } = useKeyboardShortcuts({
    setActiveTab: (index: number) => {
      const key = tabKeys[index]
      if (key) {
        setActiveTab(key)
        if (isMobile) setMobileDrawerOpen(true)
      }
    },
    deselectTool: () => {
      setActiveTool(null)
    },
    toggleHeatmap: () => {
      toggleHeatmap()
    },
    resetView: () => {
      setResetSignal((s) => s + 1)
    },
    saveReport: () => {
      reportSaveRef.current?.()
    },
  })

  useWebSocket(studyId ?? null)

  const handleTabChange = useCallback(
    (tab: TabKey) => {
      setActiveTab(tab)
      if (isMobile) {
        setMobileDrawerOpen(true)
      }
    },
    [isMobile],
  )

  // ── Fetch study on mount ──
  useEffect(() => {
    if (studyId) {
      if (isDemoMode) {
        loadDemoStudy()
      } else {
        fetchStudy(studyId)
      }
    }
    return () => {
      reset()
    }
  }, [studyId, fetchStudy, reset, isDemoMode, loadDemoStudy])

  const handleDrawingComplete = useCallback(
    async (
      imageId: string,
      geometry: { type: 'bbox' | 'polygon' | 'point'; coordinates: Record<string, unknown> },
    ) => {
      if (!studyId) return
      try {
        const created = await createAnnotation({
          study_id: studyId,
          image_id: imageId,
          created_by: 'doctor',
          geometry: { type: geometry.type, coordinates: geometry.coordinates },
        })
        addAnnotation(created)
      } catch (err) {
        console.error('Failed to create annotation:', err)
      }
    },
    [studyId, addAnnotation],
  )

  // Loading state
  if (loading) {
    return (
      <div className="flex h-full items-center justify-center bg-primary">
        <div className="text-center">
          <div className="mx-auto h-10 w-10 animate-spin rounded-full border-4 border-blue-200 border-t-blue-600" />
          <p className="mt-4 text-sm text-secondary">加载检查数据...</p>
        </div>
      </div>
    )
  }

  // Error state
  if (error) {
    return (
      <div className="flex h-full flex-col items-center justify-center text-danger bg-primary">
        <p className="text-lg font-medium">加载失败</p>
        <p className="mt-2 text-sm text-secondary">{error}</p>
        <Link
          to="/studies"
          className="mt-4 rounded-md bg-blue-600 px-4 py-2 text-sm text-white hover:bg-blue-700"
        >
          返回检查列表
        </Link>
      </div>
    )
  }

  // Not found — show demo content if demo mode is active
  if (!study) {
    if (isDemoMode) {
      // Load demo data and re-render
      loadDemoStudy()
      return (
        <div className="flex h-full items-center justify-center bg-primary">
          <div className="text-center">
            <div className="mx-auto h-10 w-10 animate-spin rounded-full border-4 border-indigo-200 border-t-indigo-600" />
            <p className="mt-4 text-sm text-secondary">加载演示数据...</p>
          </div>
        </div>
      )
    }
    return (
      <div className="flex h-full items-center justify-center text-muted bg-primary">
        <p>未找到检查数据</p>
      </div>
    )
  }

  return (
    <ViewerErrorBoundary>
      <div className="flex h-full flex-col bg-primary">
        {/* Top bar */}
        <div className="flex items-center justify-between border-b border-default bg-secondary px-6 py-3 shadow-sm">
          <div className="flex items-center gap-4">
            <Link
              to="/studies"
              className="text-sm text-accent hover:text-[var(--accent-text)]"
            >
              &larr; 返回
            </Link>
            <div className="h-4 w-px bg-inset" />
            <div className="flex items-center gap-3">
              <span className="text-sm font-semibold text-primary">
                {study.patient_id}
              </span>
              {study.study_date && (
                <span className="text-sm text-secondary">
                  {new Date(study.study_date).toLocaleDateString('zh-CN')}
                </span>
              )}
              <StatusBadge status={study.status} />
              {isDemoMode && (
                <span className="rounded-full bg-indigo-100 px-2 py-0.5 text-xs font-medium text-indigo-700 dark:bg-indigo-900/40 dark:text-indigo-300">
                  演示
                </span>
              )}
            </div>
          </div>
          <div className="flex items-center gap-3">
            {/* Keyboard shortcut hint */}
            <button
              onClick={() => setHelpVisible(true)}
              className="rounded-md px-2 py-1 text-xs text-muted transition-colors hover:bg-tertiary hover:text-secondary"
              title="快捷键 (?)"
            >
              <kbd className="rounded border border-default bg-tertiary px-1.5 py-0.5 text-xs font-medium">
                ?
              </kbd>
              <span className="ml-1 hidden sm:inline">快捷键</span>
            </button>
            <span className="text-sm text-secondary">
              {study.images?.length ?? 0} 个图像
            </span>
          </div>
        </div>

        {/* Main content */}
        <div className="flex flex-1 overflow-hidden">
          {/* Left: Viewer area */}
          <div className="flex flex-1 flex-col overflow-hidden">
            {/* Toolbar */}
            <div
              data-tour="annotation-tools"
              className="flex items-center justify-between border-b border-default bg-primary px-4 py-2"
            >
              {isDemoMode ? (
                <div className="flex items-center gap-2 rounded-lg border border-default bg-secondary px-3 py-1.5 text-xs text-muted">
                  <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v2m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                  </svg>
                  演示模式 — 标注工具已锁定
                </div>
              ) : (
                <ToolSelector
                  activeTool={activeTool}
                  onSelectTool={setActiveTool}
                  showHeatmap={showHeatmap}
                  onToggleHeatmap={toggleHeatmap}
                />
              )}
              <div className="flex items-center gap-2">
                {/* Heatmap toggle (only visible in demo mode — disabled) */}
                {isDemoMode && (
                  <button
                    data-tour="heatmap-toggle"
                    disabled
                    className="flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium text-muted opacity-60 cursor-not-allowed"
                    title="演示模式热力图不可用"
                  >
                    <svg className="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}>
                      <circle cx={8} cy={8} r={3} />
                      <circle cx={16} cy={7} r={4} />
                      <circle cx={14} cy={16} r={5} />
                      <circle cx={6} cy={17} r={2.5} />
                    </svg>
                    <span>热力图</span>
                  </button>
                )}
                {/* Sidebar toggle (desktop) */}
                <button
                  onClick={() => {
                    if (isMobile) {
                      setMobileDrawerOpen((v) => !v)
                    } else {
                      setSidebarCollapsed((v) => !v)
                    }
                  }}
                  className={clsx(
                    'rounded-md p-1.5 text-xs transition-colors',
                    isMobile && mobileDrawerOpen
                      ? 'bg-accent text-accent'
                      : 'text-secondary hover:bg-tertiary hover:text-primary',
                  )}
                  title={sidebarCollapsed ? '展开侧栏' : '收起侧栏'}
                >
                  <svg
                    className={clsx('h-4 w-4 transition-transform', sidebarCollapsed && 'rotate-180')}
                    fill="none"
                    viewBox="0 0 24 24"
                    stroke="currentColor"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth={2}
                      d={
                        isMobile
                          ? 'M5 15l7-7 7 7'
                          : 'M15 19l-7-7 7-7'
                      }
                    />
                  </svg>
                </button>
                <span className="hidden text-xs text-muted lg:inline">
                  {sidebarCollapsed ? '' : 'Shift+拖拽调整窗宽/窗位 · 滚轮缩放'}
                </span>
              </div>
            </div>

            {/* Viewer grid — use demo placeholder in demo mode */}
            <div className="flex-1 overflow-auto p-4">
              {isDemoMode ? (
                <DemoViewerGrid />
              ) : (
                <ViewerGrid
                  images={study.images}
                  annotations={annotations}
                  selectedAnnotationId={selectedAnnotationId}
                  activeTool={activeTool}
                  showHeatmap={showHeatmap}
                  onSelectAnnotation={selectAnnotation}
                  onDrawingComplete={handleDrawingComplete}
                  // Client-side CAM data and settings
                  camDataMap={camDataMap}
                  camOpacity={camOpacity}
                  camColormap={camColormap}
                  camThreshold={camThreshold}
                  camInverted={camInverted}
                  camShowRoi={camShowRoi}
                  camShowSsim={camShowSsim}
                  onCamOpacityChange={setCamOpacity}
                  onCamColormapChange={setCamColormap}
                  onCamThresholdChange={setCamThreshold}
                  onCamInvertToggle={() => setCamInverted(!camInverted)}
                  onCamShowRoiToggle={() => setCamShowRoi(!camShowRoi)}
                  onCamShowSsimToggle={() => setCamShowSsim(!camShowSsim)}
                  resetSignal={resetSignal}
                />
              )}
            </div>
          </div>

          {/* Desktop Sidebar (≥ 1024px) */}
          <div className="hidden lg:flex">
            <Sidebar
              collapsed={sidebarCollapsed}
              onToggle={() => setSidebarCollapsed((v) => !v)}
              activeTab={activeTab}
              onTabChange={handleTabChange}
              isDemoMode={isDemoMode}
            />
          </div>
        </div>

        {/* Mobile bottom drawer */}
        <MobileDrawer
          open={mobileDrawerOpen}
          onClose={() => setMobileDrawerOpen(false)}
          activeTab={activeTab}
          onTabChange={handleTabChange}
          isDemoMode={isDemoMode}
        />

        {/* Keyboard shortcuts help modal */}
        <KeyboardShortcutsModal
          visible={helpVisible}
          onClose={() => setHelpVisible(false)}
        />
      </div>
    </ViewerErrorBoundary>
  )
}
