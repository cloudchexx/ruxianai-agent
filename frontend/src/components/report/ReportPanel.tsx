import { useEffect, useState, useCallback, useRef } from 'react'
import { clsx } from 'clsx'
import * as reportApi from '@/api/reports'
import type { ReportResponse, ReportStatus } from '@/types/api'

// ─── Props ────────────────────────────────────────────

interface ReportPanelProps {
  studyId: string
}

// ─── Status badge ─────────────────────────────────────

function StatusBadge({ status }: { status: ReportStatus }) {
  const styles: Record<ReportStatus, string> = {
    draft: 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300',
    reviewed: 'bg-blue-100 text-blue-700 dark:bg-blue-900/50 dark:text-blue-300',
    signed: 'bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300',
  }
  const labels: Record<ReportStatus, string> = {
    draft: '草稿',
    reviewed: '已审阅',
    signed: '已签发',
  }

  return (
    <span
      className={clsx(
        'inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium',
        styles[status],
      )}
    >
      {labels[status]}
    </span>
  )
}

// ─── Print styles injected only when report panel mounts ────

function ReportPrintStyles() {
  const dateStr = new Date().toLocaleDateString('zh-CN')
  return (
    <style>{`
@media print {
  /* Show only report content */
  body * {
    visibility: hidden !important;
  }
  #report-content,
  #report-content * {
    visibility: visible !important;
  }
  #report-content {
    position: absolute !important;
    left: 0 !important;
    top: 0 !important;
    width: 100% !important;
    max-width: 100% !important;
    margin: 0 !important;
    padding: 15mm 0 !important;
    background: #fff !important;
    border: none !important;
    box-shadow: none !important;
    border-radius: 0 !important;
  }
  /* Override all colors for clean print */
  #report-content,
  #report-content * {
    color: #000 !important;
    background: transparent !important;
    border-color: #ccc !important;
  }
  #report-content ul {
    list-style: disc !important;
  }
  /* Typography */
  #report-content {
    font-family: "Times New Roman", "Noto Serif CJK SC", serif !important;
    font-size: 11pt !important;
    line-height: 1.6 !important;
  }
  #report-content p,
  #report-content li {
    font-size: 11pt !important;
    line-height: 1.6 !important;
  }
  #report-content h1 {
    font-size: 16pt !important;
    font-weight: bold !important;
    margin-top: 20px !important;
    margin-bottom: 10px !important;
  }
  #report-content h2 {
    font-size: 14pt !important;
    font-weight: bold !important;
    margin-top: 16px !important;
    margin-bottom: 8px !important;
  }
  #report-content h3 {
    font-size: 12pt !important;
    font-weight: bold !important;
    margin-top: 12px !important;
    margin-bottom: 6px !important;
  }
  /* Page break hints */
  #report-content h1,
  #report-content h2 {
    page-break-after: avoid !important;
    break-after: avoid !important;
  }
  #report-content hr {
    page-break-after: always !important;
    break-after: always !important;
    border: none !important;
    margin: 0 !important;
  }
  /* Print header */
  #report-content::before {
    content: "MammoCoPilot BI-RADS 报告";
    display: block;
    text-align: center;
    font-size: 14pt;
    font-weight: bold;
    color: #333 !important;
    margin-bottom: 20px;
    padding-bottom: 10px;
    border-bottom: 2px solid #333;
  }
  /* Print footer */
  #report-content::after {
    content: "MammoCoPilot | ${dateStr}";
    display: block;
    text-align: center;
    font-size: 9pt;
    color: #666 !important;
    margin-top: 20px;
    padding-top: 8px;
    border-top: 1px solid #ccc;
  }
}
    `}</style>
  )
}

// ─── Simple markdown renderer (report specific) ────────

function renderInline(text: string): React.ReactNode[] {
  const parts: React.ReactNode[] = []
  const boldRegex = /\*\*(.+?)\*\*/g
  let lastIndex = 0
  let match: RegExpExecArray | null
  let key = 0

  while ((match = boldRegex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index))
    }
    parts.push(
      <strong key={`b-${key++}`} className="font-semibold">
        {match[1]}
      </strong>,
    )
    lastIndex = boldRegex.lastIndex
  }

  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex))
  }

  return parts.length > 0 ? parts : [text]
}

function ReportMarkdown({ content }: { content: string }) {
  const lines = content.split('\n')
  const elements: React.ReactNode[] = []
  const listAccumulator: string[] = []

  const flushList = (key: number) => {
    if (listAccumulator.length > 0) {
      elements.push(
        <ul
          key={`ul-${key}`}
          className="mb-2 list-disc pl-5 text-sm text-secondary space-y-0.5"
        >
          {listAccumulator.map((item, i) => (
            <li key={i}>{renderInline(item)}</li>
          ))}
        </ul>,
      )
      listAccumulator.length = 0
    }
  }

  lines.forEach((line, index) => {
    const trimmed = line.trim()

    if (trimmed.startsWith('### ')) {
      flushList(index)
      elements.push(
        <h3
          key={index}
          className="mt-3 mb-1 text-sm font-semibold text-primary"
        >
          {trimmed.slice(4)}
        </h3>,
      )
    } else if (trimmed.startsWith('## ')) {
      flushList(index)
      elements.push(
        <h2
          key={index}
          className="mt-4 mb-1.5 text-base font-bold text-primary"
        >
          {trimmed.slice(3)}
        </h2>,
      )
    } else if (trimmed.startsWith('# ')) {
      flushList(index)
      elements.push(
        <h1
          key={index}
          className="mt-4 mb-2 text-lg font-bold text-primary"
        >
          {trimmed.slice(2)}
        </h1>,
      )
    } else if (trimmed.startsWith('- ')) {
      listAccumulator.push(trimmed.slice(2))
    } else if (trimmed.startsWith('---') || trimmed.startsWith('___')) {
      flushList(index)
      elements.push(<hr key={index} className="my-3 border-default" />)
    } else if (trimmed === '') {
      flushList(index)
      // blank line — skip
    } else {
      flushList(index)
      elements.push(
        <p key={index} className="mb-1.5 text-sm text-secondary leading-relaxed">
          {renderInline(trimmed)}
        </p>,
      )
    }
  })

  flushList(lines.length + 1)

  return <div className="space-y-0.5">{elements}</div>
}

// ─── Report Panel ─────────────────────────────────────

export default function ReportPanel({ studyId }: ReportPanelProps) {
  const [report, setReport] = useState<ReportResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [generating, setGenerating] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [editMode, setEditMode] = useState(false)
  const [editContent, setEditContent] = useState('')
  const [audience, setAudience] = useState<
    'radiologist' | 'breast_surgeon' | 'patient'
  >('radiologist')
  const [signerName, setSignerName] = useState('')
  const [showSignPrompt, setShowSignPrompt] = useState(false)
  const [showExportMenu, setShowExportMenu] = useState(false)
  const exportMenuRef = useRef<HTMLDivElement>(null)

  const fetchReport = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const r = await reportApi.getReport(studyId)
      setReport(r)
      setEditContent(r.content ?? '')
    } catch {
      // 404 means no report yet — that's OK
      setReport(null)
    } finally {
      setLoading(false)
    }
  }, [studyId])

  useEffect(() => {
    fetchReport()
  }, [fetchReport])

  // Error auto-dismiss
  useEffect(() => {
    if (error) {
      const timer = setTimeout(() => setError(null), 5000)
      return () => clearTimeout(timer)
    }
  }, [error])

  // Close export dropdown on outside click
  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (exportMenuRef.current && !exportMenuRef.current.contains(e.target as Node)) {
        setShowExportMenu(false)
      }
    }
    if (showExportMenu) {
      document.addEventListener('mousedown', handleClickOutside)
    }
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [showExportMenu])

  const handleGenerate = useCallback(async () => {
    setGenerating(true)
    setError(null)
    try {
      await reportApi.generateReport(studyId, { audience })
      await fetchReport()
    } catch (err) {
      setError(err instanceof Error ? err.message : '生成报告失败')
    } finally {
      setGenerating(false)
    }
  }, [studyId, audience, fetchReport])

  const handleSave = useCallback(async () => {
    setSaving(true)
    setError(null)
    try {
      const updated = await reportApi.updateReport(studyId, {
        content: editContent,
      })
      setReport(updated)
      setEditMode(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : '保存报告失败')
    } finally {
      setSaving(false)
    }
  }, [studyId, editContent])

  const handleCancelEdit = useCallback(() => {
    setEditMode(false)
    setEditContent(report?.content ?? '')
  }, [report])

  const handleSubmitReview = useCallback(async () => {
    setSaving(true)
    setError(null)
    try {
      const updated = await reportApi.updateReportStatus(studyId, {
        status: 'reviewed',
      })
      setReport(updated)
    } catch (err) {
      setError(err instanceof Error ? err.message : '提交审阅失败')
    } finally {
      setSaving(false)
    }
  }, [studyId])

  const handleSign = useCallback(async () => {
    if (!signerName.trim()) return
    setSaving(true)
    setError(null)
    try {
      const updated = await reportApi.updateReportStatus(studyId, {
        status: 'signed',
        signed_by: signerName.trim(),
      })
      setReport(updated)
      setShowSignPrompt(false)
      setSignerName('')
    } catch (err) {
      setError(err instanceof Error ? err.message : '签发报告失败')
    } finally {
      setSaving(false)
    }
  }, [studyId, signerName])

  const handlePrint = useCallback(() => {
    window.print()
  }, [])

  const handleCopy = useCallback(async () => {
    if (!report?.content) return
    try {
      await navigator.clipboard.writeText(report.content)
    } catch {
      const textarea = document.createElement('textarea')
      textarea.value = report.content
      document.body.appendChild(textarea)
      textarea.select()
      document.execCommand('copy')
      document.body.removeChild(textarea)
    }
  }, [report])

  // ── Render ──

  return (
    <div className="flex h-full flex-col">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-default pb-3">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-semibold text-primary">BI-RADS 报告</h3>
          {report && <StatusBadge status={report.status} />}
        </div>

        {/* Action buttons */}
        {!loading && (
          <div className="flex items-center gap-1.5">
            {!report && (
              <div className="flex items-center gap-1.5">
                <select
                  value={audience}
                  onChange={(e) =>
                    setAudience(
                      e.target.value as
                        | 'radiologist'
                        | 'breast_surgeon'
                        | 'patient',
                    )
                  }
                  className="rounded-md border border-default bg-secondary px-2 py-1 text-xs text-secondary focus:border-blue-400 focus:outline-none"
                >
                  <option value="radiologist">放射科医生版</option>
                  <option value="breast_surgeon">外科医生版</option>
                  <option value="patient">患者版</option>
                </select>
                <button
                  onClick={handleGenerate}
                  disabled={generating}
                  className={clsx(
                    'rounded-md px-2.5 py-1 text-xs font-medium transition-colors',
                    generating
                      ? 'bg-blue-200 text-blue-400 cursor-not-allowed dark:bg-blue-900 dark:text-blue-400'
                      : 'bg-blue-600 text-white hover:bg-blue-700',
                  )}
                >
                  {generating ? '生成中...' : '生成报告'}
                </button>
              </div>
            )}
            {report?.status === 'draft' && !editMode && (
              <>
                <button
                  onClick={() => setEditMode(true)}
                  className="rounded-md border border-default px-2.5 py-1 text-xs font-medium text-secondary transition-colors hover:bg-tertiary"
                >
                  编辑
                </button>
                <button
                  onClick={handleSubmitReview}
                  disabled={saving}
                  className={clsx(
                    'rounded-md px-2.5 py-1 text-xs font-medium transition-colors',
                    saving
                      ? 'bg-blue-200 text-blue-400 cursor-not-allowed dark:bg-blue-900 dark:text-blue-400'
                      : 'bg-blue-600 text-white hover:bg-blue-700',
                  )}
                >
                  {saving ? '提交中...' : '提交审阅'}
                </button>
              </>
            )}
            {report?.status === 'reviewed' && !showSignPrompt && (
              <button
                onClick={() => setShowSignPrompt(true)}
                className="rounded-md bg-green-600 px-2.5 py-1 text-xs font-medium text-white transition-colors hover:bg-green-700"
              >
                签发
              </button>
            )}
            {report && !editMode && (
              <div className="relative" ref={exportMenuRef}>
                <button
                  onClick={() => setShowExportMenu((prev) => !prev)}
                  className="rounded-md border border-default px-2.5 py-1 text-xs font-medium text-secondary transition-colors hover:bg-tertiary"
                  title="打印 / 导出PDF"
                >
                  打印 / 导出PDF
                </button>
                {showExportMenu && (
                  <div className="absolute right-0 top-full z-50 mt-1 w-48 rounded-lg border border-default bg-secondary shadow-lg">
                    <button
                      onClick={() => {
                        handlePrint()
                        setShowExportMenu(false)
                      }}
                      className="flex w-full items-center gap-2 rounded-t-lg px-3 py-2 text-xs text-secondary hover:bg-tertiary"
                    >
                      浏览器打印 (另存为PDF)
                    </button>
                    <button
                      onClick={() => {
                        handleCopy()
                        setShowExportMenu(false)
                      }}
                      className="flex w-full items-center gap-2 rounded-b-lg px-3 py-2 text-xs text-secondary hover:bg-tertiary"
                    >
                      复制报告文本
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Error banner */}
      {error && (
        <div className="mt-2 rounded-md border border-danger bg-danger px-3 py-2 text-xs text-danger">
          {error}
        </div>
      )}

      {/* Sign prompt dialog */}
      {showSignPrompt && (
        <div className="mt-3 rounded-lg border border-success bg-success p-3">
          <p className="text-xs font-medium text-success mb-2">
            请输入签发医生姓名
          </p>
          <div className="flex gap-2">
            <input
              type="text"
              value={signerName}
              onChange={(e) => setSignerName(e.target.value)}
              placeholder="医生姓名"
              className="flex-1 rounded-md border border-success bg-secondary px-2.5 py-1.5 text-xs text-primary placeholder:text-muted focus:border-green-500 focus:outline-none"
              autoFocus
            />
            <button
              onClick={handleSign}
              disabled={saving || !signerName.trim()}
              className={clsx(
                'rounded-md px-3 py-1.5 text-xs font-medium transition-colors',
                saving || !signerName.trim()
                  ? 'bg-green-200 text-green-400 cursor-not-allowed dark:bg-green-900 dark:text-green-400'
                  : 'bg-green-600 text-white hover:bg-green-700',
              )}
            >
              {saving ? '签发中...' : '确认签发'}
            </button>
            <button
              onClick={() => {
                setShowSignPrompt(false)
                setSignerName('')
              }}
              className="rounded-md border border-default px-3 py-1.5 text-xs font-medium text-secondary hover:bg-tertiary"
            >
              取消
            </button>
          </div>
        </div>
      )}

      {/* Print styles (injected <style> tag) */}
      <ReportPrintStyles />

      {/* Content area */}
      <div className="mt-3 flex-1 overflow-y-auto">
        {loading ? (
          <div className="flex items-center justify-center py-12">
            <div className="h-5 w-5 animate-spin rounded-full border-2 border-blue-200 border-t-blue-500" />
            <span className="ml-2 text-xs text-muted">加载报告...</span>
          </div>
        ) : !report ? (
          <div className="flex flex-col items-center justify-center py-12 text-center">
            <svg
              className="mb-3 h-10 w-10 text-muted"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={1.5}
                d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
              />
            </svg>
            <p className="text-sm text-muted mb-1">暂无BI-RADS报告</p>
            <p className="text-xs text-muted">
              请先完成AI诊断，然后生成报告
            </p>
          </div>
        ) : editMode ? (
          /* Edit mode */
          <div className="space-y-3">
            <textarea
              value={editContent}
              onChange={(e) => setEditContent(e.target.value)}
              className="min-h-[300px] w-full rounded-lg border border-default bg-secondary p-3 text-sm text-primary placeholder:text-muted focus:border-blue-400 focus:outline-none"
              placeholder="编辑报告内容 (Markdown格式)"
            />
            <div className="flex gap-2">
              <button
                onClick={handleSave}
                disabled={saving}
                className={clsx(
                  'rounded-md px-4 py-1.5 text-xs font-medium transition-colors',
                  saving
                    ? 'bg-blue-200 text-blue-400 cursor-not-allowed dark:bg-blue-900 dark:text-blue-400'
                    : 'bg-blue-600 text-white hover:bg-blue-700',
                )}
              >
                {saving ? '保存中...' : '保存'}
              </button>
              <button
                onClick={handleCancelEdit}
                disabled={saving}
                className="rounded-md border border-default px-4 py-1.5 text-xs font-medium text-secondary hover:bg-tertiary"
              >
                取消
              </button>
            </div>
          </div>
        ) : (
          /* View mode */
          <div id="report-content" data-print-date={new Date().toLocaleDateString('zh-CN')} className="rounded-lg border border-default bg-secondary p-4">
            {report.content ? (
              <ReportMarkdown content={report.content} />
            ) : (
              <p className="text-sm text-muted italic">报告内容为空</p>
            )}

            {/* Metadata footer */}
            <div className="mt-4 border-t border-default pt-3 space-y-1 text-xs text-muted">
              {report.reviewed_by && (
                <p>
                  审阅医师: <span className="text-secondary">{report.reviewed_by}</span>
                </p>
              )}
              {report.signed_at && (
                <p>
                  签发时间:{' '}
                  <span className="text-secondary">
                    {new Date(report.signed_at).toLocaleString('zh-CN')}
                  </span>
                </p>
              )}
              {report.updated_at && (
                <p>
                  最后更新:{' '}
                  <span className="text-secondary">
                    {new Date(report.updated_at).toLocaleString('zh-CN')}
                  </span>
                </p>
              )}
              <p>
                版本: <span className="text-secondary">{report.version}</span>
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
