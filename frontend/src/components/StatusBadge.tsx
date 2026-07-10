import { clsx } from 'clsx'
import type { StudyStatus, AnnotationStatus } from '@/types/api.ts'

type StatusType = StudyStatus | AnnotationStatus | string

const STUDY_STATUS_MAP: Record<string, { label: string; classes: string }> = {
  uploaded: {
    label: '已上传',
    classes: 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-300',
  },
  screening: {
    label: '筛选中',
    classes: 'bg-blue-100 text-blue-700 dark:bg-blue-900/50 dark:text-blue-300',
  },
  diagnosing: {
    label: '诊断中',
    classes: 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300',
  },
  diagnosed: {
    label: '已诊断',
    classes: 'bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300',
  },
  reported: {
    label: '已报告',
    classes: 'bg-purple-100 text-purple-700 dark:bg-purple-900/40 dark:text-purple-300',
  },
  signed: {
    label: '已签发',
    classes: 'bg-gray-800 text-white dark:bg-gray-600 dark:text-white',
  },
}

const ANNOTATION_STATUS_MAP: Record<AnnotationStatus, { label: string; classes: string }> = {
  proposed: {
    label: '建议',
    classes: 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/40 dark:text-yellow-300',
  },
  confirmed: {
    label: '确认',
    classes: 'bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300',
  },
  rejected: {
    label: '驳回',
    classes: 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300',
  },
  modified: {
    label: '修改',
    classes: 'bg-blue-100 text-blue-700 dark:bg-blue-900/50 dark:text-blue-300',
  },
}

interface StatusBadgeProps {
  status: StatusType
  kind?: 'study' | 'annotation'
  className?: string
}

export default function StatusBadge({ status, kind = 'study', className }: StatusBadgeProps) {
  const map = kind === 'annotation' ? ANNOTATION_STATUS_MAP : STUDY_STATUS_MAP
  const config = (map as any)[status]

  if (!config) {
    return null
  }

  return (
    <span
      className={clsx(
        'inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium',
        config.classes,
        className,
      )}
    >
      {config.label}
    </span>
  )
}
