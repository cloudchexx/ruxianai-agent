import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { listStudies } from '@/api/studies.ts'
import StatusBadge from '@/components/StatusBadge.tsx'
import { clsx } from 'clsx'
import type { StudyStatus } from '@/types/api.ts'

const STATUS_FILTERS: Array<{ value: StudyStatus | ''; label: string }> = [
  { value: '', label: '全部状态' },
  { value: 'uploaded', label: '已上传' },
  { value: 'screening', label: '筛选中' },
  { value: 'diagnosing', label: '诊断中' },
  { value: 'diagnosed', label: '已诊断' },
  { value: 'reported', label: '已报告' },
  { value: 'signed', label: '已签发' },
]

function LoadingSkeleton() {
  return (
    <div className="space-y-3">
      {Array.from({ length: 5 }).map((_, i) => (
        <div key={i} className="flex h-14 animate-pulse items-center rounded-lg bg-secondary px-4">
          <div className="h-4 w-24 rounded bg-tertiary" />
          <div className="ml-6 h-4 w-20 rounded bg-tertiary" />
          <div className="ml-6 h-5 w-14 rounded-full bg-tertiary" />
          <div className="ml-auto h-4 w-16 rounded bg-tertiary" />
        </div>
      ))}
    </div>
  )
}

function EmptyState({ onStartDemo }: { onStartDemo?: () => void }) {
  const navigate = useNavigate()

  return (
    <div className="flex flex-col items-center justify-center py-20 text-muted">
      <svg className="mb-4 h-16 w-16" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
      </svg>
      <p className="text-lg">暂无检查记录</p>
      <p className="mt-1 text-sm">上传DICOM文件开始诊断，或进入演示模式探索工作站功能</p>

      <div className="mt-6 flex items-center gap-3">
        {onStartDemo && (
          <button
            onClick={onStartDemo}
            className="flex items-center gap-2 rounded-md bg-gradient-to-r from-indigo-500 to-purple-600 px-5 py-2.5 text-sm font-medium text-white shadow-lg transition-all hover:from-indigo-600 hover:to-purple-700 hover:shadow-xl active:scale-[0.98]"
          >
            <span>🚀</span>
            <span>进入演示模式</span>
          </button>
        )}
        <Link
          to="/upload"
          className="rounded-md border border-default bg-secondary px-5 py-2.5 text-sm font-medium text-secondary transition-colors hover:bg-tertiary"
        >
          上传第一个检查
        </Link>
      </div>

      {onStartDemo && (
        <div className="mt-8 max-w-md rounded-lg border border-accent bg-accent p-4 text-center">
          <p className="text-xs text-accent leading-relaxed">
            <strong>💡 AI 辅助乳腺钼靶阅片工作站</strong>
            <br />
            演示模式将带您完整体验：四视图同步阅片 → AI自动诊断 → 病灶标注 →
            CAM热力图分析 → AI对话咨询 → BI-RADS报告生成
          </p>
        </div>
      )}
    </div>
  )
}

function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="flex flex-col items-center justify-center py-20 text-danger">
      <svg className="mb-4 h-16 w-16" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.964-.833-2.732 0L4.082 16.5c-.77.833.192 2.5 1.732 2.5z" />
      </svg>
      <p className="text-lg font-medium">加载失败</p>
      <p className="mt-1 text-sm">{message}</p>
      <button
        onClick={onRetry}
        className="mt-4 rounded-md bg-danger px-4 py-2 text-sm font-medium text-danger transition-colors hover:bg-danger/80"
      >
        重试
      </button>
    </div>
  )
}

interface StudyListProps {
  onStartDemo?: () => void
}

export default function StudyList({ onStartDemo }: StudyListProps) {
  const navigate = useNavigate()
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState<StudyStatus | ''>('')
  const [offset, setOffset] = useState(0)
  const limit = 20

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['studies', search, statusFilter, offset, limit],
    queryFn: () =>
      listStudies({
        offset,
        limit,
        patient_code: search || undefined,
        status: statusFilter || undefined,
      }),
  })

  const total = data?.total ?? 0
  const totalPages = Math.max(1, Math.ceil(total / limit))
  const currentPage = Math.floor(offset / limit) + 1

  const goToPage = (page: number) => {
    setOffset((page - 1) * limit)
  }

  return (
    <div className="mx-auto max-w-6xl px-6 py-6">
      {/* Header */}
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-primary">检查列表</h1>
        <p className="mt-1 text-sm text-secondary">
          管理和查看所有乳腺X线检查与AI诊断结果
        </p>
      </div>

      {/* Upload button */}
      <div className="mb-4 flex items-center justify-between">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative max-w-sm flex-1">
          <svg
            className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"
            />
          </svg>
          <input
            type="text"
            placeholder="搜索患者编号..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value)
              setOffset(0)
            }}
            className="w-full rounded-lg border border-default bg-secondary py-2 pl-10 pr-4 text-sm text-primary placeholder:text-muted outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
          />
        </div>

        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value as StudyStatus | '')
            setOffset(0)
          }}
          className="rounded-lg border border-default bg-secondary px-3 py-2 text-sm text-primary outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
        >
          {STATUS_FILTERS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
        </div>

        <Link
          to="/upload"
          className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
        >
          + 上传检查
        </Link>
      </div>

      {/* Content */}
      {isLoading ? (
        <LoadingSkeleton />
      ) : isError ? (
        <ErrorState
          message={error instanceof Error ? error.message : '未知错误'}
          onRetry={() => refetch()}
        />
      ) : !data || data.items.length === 0 ? (
        <EmptyState onStartDemo={onStartDemo} />
      ) : (
        <>
          {/* Table */}
          <div
            data-tour="study-table"
            className="overflow-hidden rounded-lg border border-default bg-secondary shadow-sm"
          >
            <table className="min-w-full divide-default">
              <thead className="bg-tertiary">
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-secondary">
                    患者编号
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-secondary">
                    检查日期
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-secondary">
                    状态
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-secondary">
                    风险评分
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-secondary">
                    BI-RADS
                  </th>
                  <th className="px-4 py-3 text-right text-xs font-medium uppercase tracking-wider text-secondary">
                    创建时间
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-default">
                {data.items.map((study) => (
                  <tr
                    key={study.id}
                    onClick={() => navigate(`/studies/${study.id}`)}
                    className="cursor-pointer transition-colors hover:bg-accent"
                    data-tour="study-row"
                  >
                    <td className="whitespace-nowrap px-4 py-3 text-sm font-medium text-primary">
                      {study.patient_code}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-sm text-secondary">
                      {study.study_date
                        ? new Date(study.study_date).toLocaleDateString('zh-CN')
                        : '-'}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <StatusBadge status={study.status} />
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-sm text-secondary">
                      {study.stage1_risk ?? '-'}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-sm">
                      {study.birads_overall != null ? (
                        <span
                          className={clsx(
                            'inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium',
                            (() => {
                              const n = parseInt(study.birads_overall!)
                              return isNaN(n)
                                ? 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-300'
                                : n <= 2
                                  ? 'bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300'
                                  : n <= 4
                                    ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'
                                    : 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300'
                            })(),
                          )}
                        >
                          BI-RADS {study.birads_overall}
                        </span>
                      ) : (
                        '-'
                      )}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right text-sm text-secondary">
                      {new Date(study.created_at).toLocaleString('zh-CN')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          <div className="mt-4 flex items-center justify-between">
            <p className="text-sm text-secondary">
              共 {total} 条记录，第 {currentPage}/{totalPages} 页
            </p>
            <div className="flex items-center gap-2">
              <button
                onClick={() => goToPage(currentPage - 1)}
                disabled={currentPage <= 1}
                className="rounded-md border border-default bg-secondary px-3 py-1.5 text-sm text-secondary hover:bg-tertiary disabled:cursor-not-allowed disabled:opacity-50"
              >
                上一页
              </button>
              {Array.from({ length: Math.min(totalPages, 5) }).map((_, i) => {
                const page = i + 1
                return (
                  <button
                    key={page}
                    onClick={() => goToPage(page)}
                    className={clsx(
                      'rounded-md px-3 py-1.5 text-sm',
                      page === currentPage
                        ? 'bg-blue-600 text-white'
                        : 'border border-default bg-secondary text-secondary hover:bg-tertiary',
                    )}
                  >
                    {page}
                  </button>
                )
              })}
              <button
                onClick={() => goToPage(currentPage + 1)}
                disabled={currentPage >= totalPages}
                className="rounded-md border border-default bg-secondary px-3 py-1.5 text-sm text-secondary hover:bg-tertiary disabled:cursor-not-allowed disabled:opacity-50"
              >
                下一页
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
