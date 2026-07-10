import { useState, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { uploadStudy } from '@/api/studies.ts'
import type { StudyUploadResponse } from '@/types/api.ts'

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function todayStr(): string {
  const d = new Date()
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

const SUPPORTED_EXTENSIONS = ['.dcm', '.dicom', '.jpg', '.jpeg', '.png']

function hasValidExtension(filename: string): boolean {
  const lower = filename.toLowerCase()
  return SUPPORTED_EXTENSIONS.some((ext) => lower.endsWith(ext))
}

export default function UploadStudy() {
  const navigate = useNavigate()
  const fileInputRef = useRef<HTMLInputElement>(null)

  const [files, setFiles] = useState<File[]>([])
  const [patientCode, setPatientCode] = useState('')
  const [studyDate, setStudyDate] = useState(todayStr())
  const [isUploading, setIsUploading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [successData, setSuccessData] = useState<StudyUploadResponse | null>(null)
  const [isDragOver, setIsDragOver] = useState(false)

  // ─── File handling ──────────────────────────────────────────────────────────

  const addFiles = (newFiles: File[]) => {
    setError(null)
    const combined = [...files, ...newFiles]
    if (combined.length > 4) {
      setError('最多只能上传 4 个文件（DICOM / JPEG / PNG）')
      return
    }
    for (const f of newFiles) {
      if (!hasValidExtension(f.name)) {
        setError(`不支持的文件格式: "${f.name}"。支持: .dcm, .jpg, .jpeg, .png`)
        return
      }
    }
    setFiles(combined)
  }

  const removeFile = (index: number) => {
    setFiles((prev) => prev.filter((_, i) => i !== index))
    setError(null)
  }

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragOver(false)
    addFiles(Array.from(e.dataTransfer.files))
  }

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragOver(true)
  }

  const handleDragEnter = (e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragOver(true)
  }

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragOver(false)
  }

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      addFiles(Array.from(e.target.files))
      // Reset so same file can be re-selected
      e.target.value = ''
    }
  }

  // ─── Submission ─────────────────────────────────────────────────────────────

  const handleSubmit = async () => {
    setError(null)

    if (!patientCode.trim()) {
      setError('请输入患者编号')
      return
    }
    if (files.length === 0) {
      setError('请选择至少一个影像文件')
      return
    }
    if (files.length > 4) {
      setError('最多只能上传 4 个文件')
      return
    }

    setIsUploading(true)

    try {
      const formData = new FormData()
      formData.append('patient_code', patientCode.trim())
      formData.append('study_date', studyDate || todayStr())
      for (const f of files) {
        formData.append('files', f)
      }

      const result = await uploadStudy(formData)
      setSuccessData(result)
    } catch (err) {
      setError(err instanceof Error ? err.message : '上传失败，请重试')
    } finally {
      setIsUploading(false)
    }
  }

  // ─── Success state ──────────────────────────────────────────────────────────

  if (successData) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-primary px-4">
        <div className="w-full max-w-md rounded-xl border border-default bg-secondary p-8 text-center shadow-sm">
          <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-success">
            <svg
              className="h-8 w-8 text-success"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M5 13l4 4L19 7"
              />
            </svg>
          </div>
          <h2 className="mb-2 text-xl font-semibold text-primary">上传成功!</h2>
          <p className="mb-6 text-sm text-secondary">
            患者编号: {patientCode} | 共 {successData.images.length} 个影像
          </p>
          <button
            onClick={() => navigate(`/studies/${successData.study_id}`)}
            className="inline-block rounded-md bg-blue-600 px-6 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-700"
          >
            查看检查 →
          </button>
        </div>
      </div>
    )
  }

  // ─── Form state ─────────────────────────────────────────────────────────────

  return (
    <div className="flex min-h-screen items-center justify-center bg-primary px-4 py-8">
      <div className="w-full max-w-lg rounded-xl border border-default bg-secondary p-8 shadow-sm">
        <h1 className="mb-1 text-2xl font-bold text-primary">上传检查</h1>
        <p className="mb-6 text-sm text-secondary">上传乳腺X线影像文件进行AI诊断（支持 DICOM / JPEG / PNG）</p>

        {/* ── 患者编号 ────────────────────────────────────────────────────── */}
        <div className="mb-4">
          <label className="mb-1 block text-sm font-medium text-primary">
            患者编号 <span className="text-danger">*</span>
          </label>
          <input
            type="text"
            value={patientCode}
            onChange={(e) => setPatientCode(e.target.value)}
            placeholder="例如: P001"
            disabled={isUploading}
            className="w-full rounded-lg border border-default bg-secondary px-3 py-2 text-sm text-primary placeholder:text-muted outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 disabled:cursor-not-allowed disabled:bg-tertiary"
          />
        </div>

        {/* ── 检查日期 ────────────────────────────────────────────────────── */}
        <div className="mb-4">
          <label className="mb-1 block text-sm font-medium text-primary">
            检查日期
          </label>
          <input
            type="date"
            value={studyDate}
            onChange={(e) => setStudyDate(e.target.value)}
            disabled={isUploading}
            className="w-full rounded-lg border border-default bg-secondary px-3 py-2 text-sm text-primary outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 disabled:cursor-not-allowed disabled:bg-tertiary"
          />
        </div>

        {/* ── 影像文件 ───────────────────────────────────────────────────── */}
        <div className="mb-4">
          <label className="mb-1 block text-sm font-medium text-primary">
            影像文件 <span className="text-danger">*</span>
          </label>

          <div
            onDragOver={handleDragOver}
            onDragEnter={handleDragEnter}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
            className={`relative cursor-pointer rounded-lg border-2 border-dashed text-center transition-colors ${
              isDragOver
                ? 'border-blue-500 bg-accent'
                : 'border-default bg-tertiary hover:border-[var(--text-muted)]'
            } ${files.length > 0 ? 'p-4' : 'p-8'}`}
          >
            {files.length === 0 ? (
              /* Empty drop zone */
              <div className="flex flex-col items-center">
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
                    d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12"
                  />
                </svg>
                <p className="text-sm text-secondary">
                  拖拽影像文件到此处或点击选择
                </p>
                <p className="mt-1 text-xs text-muted">
                  支持 .dcm / .jpg / .jpeg / .png 文件，最多 4 个
                </p>
              </div>
            ) : (
              /* File list */
              <div className="space-y-2">
                {files.map((file, i) => (
                  <div
                    key={`${file.name}-${i}`}
                    className="flex items-center justify-between rounded-md border border-default bg-secondary px-3 py-2"
                  >
                    <div className="flex min-w-0 items-center">
                      <svg
                        className="mr-2 h-4 w-4 flex-shrink-0 text-blue-500"
                        fill="none"
                        viewBox="0 0 24 24"
                        stroke="currentColor"
                      >
                        <path
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          strokeWidth={2}
                          d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
                        />
                      </svg>
                      <span className="truncate text-sm text-primary">
                        {file.name}
                      </span>
                    </div>
                    <div className="flex flex-shrink-0 items-center gap-2">
                      <span className="text-xs text-muted">
                        {formatFileSize(file.size)}
                      </span>
                      {!isUploading && (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation()
                            removeFile(i)
                          }}
                          className="text-muted transition-colors hover:text-danger"
                        >
                          <svg
                            className="h-4 w-4"
                            fill="none"
                            viewBox="0 0 24 24"
                            stroke="currentColor"
                          >
                            <path
                              strokeLinecap="round"
                              strokeLinejoin="round"
                              strokeWidth={2}
                              d="M6 18L18 6M6 6l12 12"
                            />
                          </svg>
                        </button>
                      )}
                    </div>
                  </div>
                ))}
                <p className="pt-1 text-center text-xs text-muted">
                  点击或拖拽添加更多文件（最多4个）
                </p>
              </div>
            )}

            <input
              ref={fileInputRef}
              type="file"
              accept=".dcm,.dicom,.jpg,.jpeg,.png"
              multiple
              onChange={handleFileSelect}
              className="hidden"
            />
          </div>

          <p className="mt-1 text-xs text-muted">
            已选 {files.length}/4 个文件
          </p>
        </div>

        {/* ── Error ────────────────────────────────────────────────────────── */}
        {error && (
          <div className="mb-4 rounded-lg border border-danger bg-danger px-4 py-3 text-sm text-danger">
            {error}
          </div>
        )}

        {/* ── Upload progress (indeterminate) ──────────────────────────────── */}
        {isUploading && (
          <div className="mb-4">
            <div className="mb-1 flex items-center gap-2 text-sm text-secondary">
              <svg
                className="h-4 w-4 animate-spin"
                fill="none"
                viewBox="0 0 24 24"
              >
                <circle
                  className="opacity-25"
                  cx="12"
                  cy="12"
                  r="10"
                  stroke="currentColor"
                  strokeWidth="4"
                />
                <path
                  className="opacity-75"
                  fill="currentColor"
                  d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
                />
              </svg>
              <span>正在上传...</span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-tertiary">
              <div className="h-full w-1/2 animate-pulse rounded-full bg-blue-600" />
            </div>
          </div>
        )}

        {/* ── Submit ───────────────────────────────────────────────────────── */}
        <button
          onClick={handleSubmit}
          disabled={isUploading || files.length === 0}
          className="flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-gray-400 dark:disabled:bg-gray-600"
        >
          {isUploading ? (
            <>
              <svg
                className="h-4 w-4 animate-spin"
                fill="none"
                viewBox="0 0 24 24"
              >
                <circle
                  className="opacity-25"
                  cx="12"
                  cy="12"
                  r="10"
                  stroke="currentColor"
                  strokeWidth="4"
                />
                <path
                  className="opacity-75"
                  fill="currentColor"
                  d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
                />
              </svg>
              正在上传...
            </>
          ) : (
            '上传'
          )}
        </button>
      </div>
    </div>
  )
}
