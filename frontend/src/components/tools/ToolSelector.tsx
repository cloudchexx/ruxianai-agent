import React from 'react'
import { clsx } from 'clsx'

// ─── Props ───────────────────────────────────────────────────────────────────

export interface ToolSelectorProps {
  activeTool: string | null
  onSelectTool: (tool: string | null) => void
  showHeatmap: boolean
  onToggleHeatmap: () => void
}

// ─── Tool definitions ────────────────────────────────────────────────────────

interface ToolDef {
  id: string | null
  label: string
  icon: React.ReactNode
}

const TOOLS: ToolDef[] = [
  {
    id: null,
    label: '选择',
    icon: (
      <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z" />
      </svg>
    ),
  },
  {
    id: 'bbox',
    label: '矩形标注',
    icon: (
      <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <rect x={4} y={4} width={16} height={16} rx={2} />
      </svg>
    ),
  },
  {
    id: 'polygon',
    label: '多边形标注',
    icon: (
      <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <polygon points="12,4 20,18 4,18" />
      </svg>
    ),
  },
  {
    id: 'point',
    label: '点标注',
    icon: (
      <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <circle cx={12} cy={12} r={4} fill="currentColor" />
      </svg>
    ),
  },
]

// ─── Component ───────────────────────────────────────────────────────────────

// ─── Heatmap icon ────────────────────────────────────────────────────────────

function HeatmapIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}>
      <circle cx={8} cy={8} r={3} />
      <circle cx={16} cy={7} r={4} />
      <circle cx={14} cy={16} r={5} />
      <circle cx={6} cy={17} r={2.5} />
    </svg>
  )
}

// ─── Component ───────────────────────────────────────────────────────────────

const ToolSelector: React.FC<ToolSelectorProps> = ({
  activeTool,
  onSelectTool,
  showHeatmap,
  onToggleHeatmap,
}) => {
  return (
    <div className="flex items-center gap-1 rounded-lg border border-default bg-secondary p-1 shadow-sm">
      {TOOLS.map((tool) => {
        const isActive = activeTool === tool.id
        return (
          <button
            key={tool.id ?? '__select'}
            onClick={() => onSelectTool(tool.id)}
            className={clsx(
              'flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors',
              isActive
                ? 'bg-accent text-accent'
                : 'text-secondary hover:bg-tertiary hover:text-primary',
            )}
            title={tool.label}
          >
            {tool.icon}
            <span>{tool.label}</span>
          </button>
        )
      })}

      {/* Separator */}
      <div className="mx-1 h-5 w-px bg-inset" />

      {/* Heatmap toggle */}
      <button
        onClick={onToggleHeatmap}
        className={clsx(
          'flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors',
          showHeatmap
            ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'
            : 'text-secondary hover:bg-tertiary hover:text-primary',
        )}
        title={showHeatmap ? '关闭热力图' : 'CAM热力图'}
      >
        <HeatmapIcon className="h-4 w-4" />
        <span>热力图</span>
      </button>
    </div>
  )
}

export default React.memo(ToolSelector)
