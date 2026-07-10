/**
 * CamControls — floating control panel for the client-side CAM heatmap.
 *
 * Appears when the heatmap overlay is enabled. Provides:
 * - Opacity slider
 * - Colormap selector (Jet, Viridis, Hot, Inferno, Turbo)
 * - Threshold slider (hide low-activation regions)
 * - Invert toggle
 * - Show ROI markers toggle
 * - Show SSIM comparison toggle
 *
 * Position: floating over the bottom-right of the image grid.
 */

import React, { useCallback } from 'react'
import { clsx } from 'clsx'
import type { CamColormapName } from '@/store/studyStore.ts'

// ─── Colormap options ────────────────────────────────────────────────────────

const COLORMAP_OPTIONS: Array<{ value: CamColormapName; label: string }> = [
  { value: 'jet', label: 'Jet' },
  { value: 'viridis', label: 'Viridis' },
  { value: 'hot', label: 'Hot' },
  { value: 'inferno', label: 'Inferno' },
  { value: 'turbo', label: 'Turbo' },
]

// ─── Props ───────────────────────────────────────────────────────────────────

export interface CamControlsProps {
  opacity: number
  colormap: CamColormapName
  threshold: number
  inverted: boolean
  showRoi: boolean
  showSsim: boolean
  onOpacityChange: (v: number) => void
  onColormapChange: (v: CamColormapName) => void
  onThresholdChange: (v: number) => void
  onInvertToggle: () => void
  onShowRoiToggle: () => void
  onShowSsimToggle: () => void
}

// ─── Slider helper ───────────────────────────────────────────────────────────

function Slider({
  label,
  value,
  min = 0,
  max = 1,
  step = 0.01,
  onChange,
  formatValue,
}: {
  label: string
  value: number
  min?: number
  max?: number
  step?: number
  onChange: (v: number) => void
  formatValue?: (v: number) => string
}) {
  return (
    <div className="flex items-center gap-2">
      <span className="w-16 shrink-0 text-[10px] font-medium text-secondary">
        {label}
      </span>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(parseFloat(e.target.value))}
        className="h-1 w-full cursor-pointer appearance-none rounded-full bg-inset accent-blue-500
                   [&::-webkit-slider-thumb]:h-3 [&::-webkit-slider-thumb]:w-3 [&::-webkit-slider-thumb]:appearance-none
                   [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-blue-500"
      />
      <span className="w-8 text-right text-[10px] text-muted tabular-nums">
        {formatValue ? formatValue(value) : value.toFixed(2)}
      </span>
    </div>
  )
}

// ─── Toggle button ───────────────────────────────────────────────────────────

function Toggle({
  label,
  active,
  onToggle,
}: {
  label: string
  active: boolean
  onToggle: () => void
}) {
  return (
    <button
      onClick={onToggle}
      className={clsx(
        'rounded px-2 py-0.5 text-[10px] font-medium transition-colors',
        active
          ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/50 dark:text-blue-300'
          : 'bg-[var(--bg-tertiary)] text-secondary hover:bg-[var(--bg-inset)] hover:text-primary',
      )}
    >
      {label}
    </button>
  )
}

// ─── Component ───────────────────────────────────────────────────────────────

const CamControls: React.FC<CamControlsProps> = ({
  opacity,
  colormap,
  threshold,
  inverted,
  showRoi,
  showSsim,
  onOpacityChange,
  onColormapChange,
  onThresholdChange,
  onInvertToggle,
  onShowRoiToggle,
  onShowSsimToggle,
}) => {
  const handleColormapChange = useCallback(
    (e: React.ChangeEvent<HTMLSelectElement>) => {
      onColormapChange(e.target.value as CamColormapName)
    },
    [onColormapChange],
  )

  return (
    <div
      className="pointer-events-auto absolute bottom-2 right-2 z-30 flex flex-col gap-2
                 rounded-lg border border-default bg-[var(--bg-secondary)]/90 p-3 shadow-lg
                 backdrop-blur-sm"
      style={{ minWidth: 180, maxWidth: 220 }}
    >
      <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-muted">
        CAM 设置
      </div>

      {/* Opacity */}
      <Slider
        label="不透明度"
        value={opacity}
        onChange={onOpacityChange}
        formatValue={(v) => `${Math.round(v * 100)}%`}
      />

      {/* Threshold */}
      <Slider
        label="阈值"
        value={threshold}
        onChange={onThresholdChange}
        formatValue={(v) => `${Math.round(v * 100)}%`}
      />

      {/* Colormap select */}
      <div className="flex items-center gap-2">
        <span className="w-16 shrink-0 text-[10px] font-medium text-secondary">
          色图
        </span>
        <select
          value={colormap}
          onChange={handleColormapChange}
          className="flex-1 rounded border border-default bg-[var(--bg-primary)] px-1.5 py-1
                     text-[10px] text-primary outline-none focus:border-blue-500"
        >
          {COLORMAP_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </div>

      {/* Toggle row */}
      <div className="flex flex-wrap gap-1.5">
        <Toggle label="反转" active={inverted} onToggle={onInvertToggle} />
        <Toggle label="ROI" active={showRoi} onToggle={onShowRoiToggle} />
        <Toggle label="SSIM" active={showSsim} onToggle={onShowSsimToggle} />
      </div>
    </div>
  )
}

export default React.memo(CamControls)
