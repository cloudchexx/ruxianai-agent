import React from 'react'
import type { AnnotationResponse } from '@/types/api.ts'

// ─── Status → colour mapping ─────────────────────────────────────────────────

const STATUS_COLORS: Record<string, string> = {
  proposed: '#eab308',   // yellow
  confirmed: '#22c55e',  // green
  rejected: '#ef4444',   // red
  modified: '#3b82f6',   // blue
}

function getColor(status: string | null | undefined): string {
  if (status && STATUS_COLORS[status]) return STATUS_COLORS[status]
  return '#eab308' // default = proposed (yellow)
}

// ─── Props ───────────────────────────────────────────────────────────────────

export interface AnnotationOverlayProps {
  annotations: AnnotationResponse[]
  selectedId?: string | null
  /** Image natural pixel width (from ImageResponse.width) */
  imageWidth: number
  /** Image natural pixel height (from ImageResponse.height) */
  imageHeight: number
  /** Called when an annotation is clicked */
  onSelect?: (id: string) => void
}

// ─── Coordinate helpers ──────────────────────────────────────────────────────

interface BboxCoords {
  x: number
  y: number
  width: number
  height: number
}

interface PolygonCoords {
  points: Array<[number, number]>
}

interface PointCoords {
  x: number
  y: number
}

function isBboxCoords(val: unknown): val is BboxCoords {
  if (!val || typeof val !== 'object') return false
  const v = val as Record<string, unknown>
  return (
    typeof v.x === 'number' &&
    typeof v.y === 'number' &&
    typeof v.width === 'number' &&
    typeof v.height === 'number'
  )
}

function isPolygonCoords(val: unknown): val is PolygonCoords {
  if (!val || typeof val !== 'object') return false
  const v = val as Record<string, unknown>
  if (!Array.isArray(v.points)) return false
  return v.points.every(
    (p: unknown) =>
      Array.isArray(p) &&
      p.length === 2 &&
      typeof p[0] === 'number' &&
      typeof p[1] === 'number',
  )
}

function isPointCoords(val: unknown): val is PointCoords {
  if (!val || typeof val !== 'object') return false
  const v = val as Record<string, unknown>
  return typeof v.x === 'number' && typeof v.y === 'number'
}

// ─── Component ───────────────────────────────────────────────────────────────

const AnnotationOverlay: React.FC<AnnotationOverlayProps> = ({
  annotations,
  selectedId,
  imageWidth,
  imageHeight,
  onSelect,
}) => {
  if (annotations.length === 0 || imageWidth === 0 || imageHeight === 0) {
    return null
  }

  return (
    <svg
      viewBox={`0 0 ${imageWidth} ${imageHeight}`}
      preserveAspectRatio="xMidYMid meet"
      style={{
        position: 'absolute',
        inset: 0,
        width: '100%',
        height: '100%',
        pointerEvents: 'none',
      }}
    >
      {annotations.map((ann) => {
        const coords = ann.coordinates
        const color = getColor(ann.status)
        const isSelected = ann.id === selectedId
        const strokeWidth = isSelected ? 3 : 2
        const dashArray = isSelected ? '6,3' : undefined
        const fillOpacity = 0.15

        if (!coords) return null

          // ── BBOX ──
        if (ann.geometry_type === 'bbox' && isBboxCoords(coords)) {
          return (
            <g key={ann.id} className={isSelected ? 'animate-pulse-ring' : ''}>
              <rect
                x={coords.x}
                y={coords.y}
                width={coords.width}
                height={coords.height}
                fill={color}
                fillOpacity={fillOpacity}
                stroke={color}
                strokeWidth={strokeWidth}
                strokeDasharray={dashArray}
                rx={2}
                style={{ pointerEvents: 'auto', cursor: 'pointer' }}
                onClick={() => onSelect?.(ann.id)}
              />
              {/* Label above bbox */}
              <text
                x={coords.x}
                y={coords.y - 4}
                fill={color}
                fontSize={11}
                fontWeight={600}
                style={{ pointerEvents: 'none' }}
              >
                {ann.finding_type ?? ann.id.slice(0, 8)}
              </text>
            </g>
          )
        }

        // ── POLYGON ──
        if (ann.geometry_type === 'polygon' && isPolygonCoords(coords)) {
          const pointsStr = coords.points
            .map((p) => `${p[0]},${p[1]}`)
            .join(' ')
          return (
            <g key={ann.id} className={isSelected ? 'animate-pulse-ring' : ''}>
              <polygon
                points={pointsStr}
                fill={color}
                fillOpacity={fillOpacity}
                stroke={color}
                strokeWidth={strokeWidth}
                strokeDasharray={dashArray}
                style={{ pointerEvents: 'auto', cursor: 'pointer' }}
                onClick={() => onSelect?.(ann.id)}
              />
              {coords.points.length > 0 && (
                <text
                  x={coords.points[0][0]}
                  y={coords.points[0][1] - 4}
                  fill={color}
                  fontSize={11}
                  fontWeight={600}
                  style={{ pointerEvents: 'none' }}
                >
                  {ann.finding_type ?? ann.id.slice(0, 8)}
                </text>
              )}
            </g>
          )
        }

        // ── POINT ──
        if (ann.geometry_type === 'point' && isPointCoords(coords)) {
          return (
            <g key={ann.id} className={isSelected ? 'animate-pulse-ring' : ''}>
              <circle
                cx={coords.x}
                cy={coords.y}
                r={6}
                fill={color}
                fillOpacity={fillOpacity}
                stroke={color}
                strokeWidth={strokeWidth}
                strokeDasharray={dashArray}
                style={{ pointerEvents: 'auto', cursor: 'pointer' }}
                onClick={() => onSelect?.(ann.id)}
              />
              <circle
                cx={coords.x}
                cy={coords.y}
                r={1.5}
                fill={color}
                style={{ pointerEvents: 'none' }}
              />
              <text
                x={coords.x + 8}
                y={coords.y + 4}
                fill={color}
                fontSize={11}
                fontWeight={600}
                style={{ pointerEvents: 'none' }}
              >
                {ann.finding_type ?? ann.id.slice(0, 8)}
              </text>
            </g>
          )
        }

        return null
      })}
    </svg>
  )
}

export default React.memo(AnnotationOverlay)
