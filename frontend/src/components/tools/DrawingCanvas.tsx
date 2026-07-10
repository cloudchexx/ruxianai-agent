import React, { useState, useCallback, useEffect, useRef } from 'react'

// ─── Types ───────────────────────────────────────────────────────────────────

export type DrawMode = 'bbox' | 'polygon' | 'point' | null

interface Point {
  x: number
  y: number
}

interface CompletedGeometry {
  type: 'bbox' | 'polygon' | 'point'
  coordinates: Record<string, unknown>
}

export interface DrawingCanvasProps {
  /** Image natural pixel width */
  width: number
  /** Image natural pixel height */
  height: number
  /** Current drawing mode. null = passthrough / invisible. */
  mode: DrawMode
  /** Called when a shape is completed. Receives geometry matching API format. */
  onComplete: (geometry: CompletedGeometry) => void
}

/**
 * Transparent SVG overlay for drawing annotations.
 *
 * Behaviour per mode:
 *  - `bbox`:   mousedown → start corner, mousemove → preview, mouseup → confirm
 *  - `polygon`: click → add vertex, double-click → close & confirm
 *  - `point`:   click → place point → immediate confirm
 *  - `null`:    invisible, pointer-events: none
 */
const DrawingCanvas: React.FC<DrawingCanvasProps> = ({
  width,
  height,
  mode,
  onComplete,
}) => {
  // ── Bbox state ──
  const [bboxStart, setBboxStart] = useState<Point | null>(null)
  const [bboxCurrent, setBboxCurrent] = useState<Point | null>(null)
  const isDrawingBbox = useRef(false)

  // ── Polygon state ──
  const [polyPoints, setPolyPoints] = useState<Point[]>([])
  const [polyPreview, setPolyPreview] = useState<Point | null>(null)

  // ── Cursor ──
  const cursorClass =
    mode === 'bbox' || mode === 'point' || mode === 'polygon'
      ? 'cursor-crosshair'
      : ''

  // ── Reset drawing when mode changes ──
  useEffect(() => {
    setBboxStart(null)
    setBboxCurrent(null)
    isDrawingBbox.current = false
    setPolyPoints([])
    setPolyPreview(null)
  }, [mode])

  // ── Coordinate helpers ──
  const svgRef = useRef<SVGSVGElement | null>(null)

  const svgPoint = useCallback(
    (clientX: number, clientY: number): Point => {
      const svg = svgRef.current
      if (!svg) return { x: 0, y: 0 }
      const pt = svg.createSVGPoint()
      pt.x = clientX
      pt.y = clientY
      const ctm = svg.getScreenCTM()?.inverse()
      if (!ctm) return { x: 0, y: 0 }
      const transformed = pt.matrixTransform(ctm)
      return { x: transformed.x, y: transformed.y }
    },
    [],
  )

  // ── Mouse handlers ──

  const handleMouseDown = useCallback(
    (e: React.MouseEvent<SVGSVGElement>) => {
      if (mode === 'bbox') {
        const p = svgPoint(e.clientX, e.clientY)
        setBboxStart(p)
        setBboxCurrent(p)
        isDrawingBbox.current = true
      }
    },
    [mode, svgPoint],
  )

  const handleMouseMove = useCallback(
    (e: React.MouseEvent<SVGSVGElement>) => {
      if (!isDrawingBbox.current || mode !== 'bbox') return
      const p = svgPoint(e.clientX, e.clientY)
      setBboxCurrent(p)

    },
    [mode, svgPoint],
  )

  const handleMouseUp = useCallback(
    (e: React.MouseEvent<SVGSVGElement>) => {
      if (mode === 'bbox' && isDrawingBbox.current && bboxStart) {
        isDrawingBbox.current = false
        const end = svgPoint(e.clientX, e.clientY)
        const x = Math.min(bboxStart.x, end.x)
        const y = Math.min(bboxStart.y, end.y)
        const w = Math.abs(end.x - bboxStart.x)
        const h = Math.abs(end.y - bboxStart.y)

        // Ignore tiny clicks (drag threshold)
        if (w < 5 && h < 5) {
          setBboxStart(null)
          setBboxCurrent(null)
          return
        }

        onComplete({
          type: 'bbox',
          coordinates: { x, y, width: w, height: h },
        })
        setBboxStart(null)
        setBboxCurrent(null)
      }
    },
    [mode, bboxStart, svgPoint, onComplete],
  )

  const handleClick = useCallback(
    (e: React.MouseEvent<SVGSVGElement>) => {
      if (mode === 'point') {
        const p = svgPoint(e.clientX, e.clientY)
        onComplete({
          type: 'point',
          coordinates: { x: p.x, y: p.y },
        })
      }
    },
    [mode, svgPoint, onComplete],
  )

  const handlePolygonClick = useCallback(
    (e: React.MouseEvent<SVGSVGElement>) => {
      if (mode !== 'polygon') return
      const p = svgPoint(e.clientX, e.clientY)
      setPolyPoints((prev) => [...prev, p])
    },
    [mode, svgPoint],
  )

  const handleDoubleClick = useCallback(
    (_e: React.MouseEvent<SVGSVGElement>) => {
      if (mode !== 'polygon' || polyPoints.length < 2) return
      // Close polygon with current preview point or last point
      const lastPt = polyPreview ?? polyPoints[polyPoints.length - 1]

      onComplete({
        type: 'polygon',
        coordinates: {
          points: [...polyPoints, lastPt].map((p) => [p.x, p.y]),
        },
      })
      setPolyPoints([])
      setPolyPreview(null)
    },
    [mode, polyPoints, polyPreview, onComplete],
  )

  // ── Bbox preview rect ──
  const bboxPreviewRect =
    mode === 'bbox' && bboxStart && bboxCurrent
      ? (() => {
          const x = Math.min(bboxStart.x, bboxCurrent.x)
          const y = Math.min(bboxStart.y, bboxCurrent.y)
          const w = Math.abs(bboxCurrent.x - bboxStart.x)
          const h = Math.abs(bboxCurrent.y - bboxStart.y)
          return { x, y, width: w, height: h }
        })()
      : null

  // ── Polygon preview ──
  const polyPreviewPoints =
    mode === 'polygon' ? [...polyPoints, ...(polyPreview ? [polyPreview] : [])] : []

  if (mode === null || width === 0 || height === 0) {
    return null
  }

  return (
    <svg
      ref={svgRef}
      viewBox={`0 0 ${width} ${height}`}
      preserveAspectRatio="xMidYMid meet"
      className={cursorClass}
      style={{
        position: 'absolute',
        inset: 0,
        width: '100%',
        height: '100%',
        pointerEvents: mode ? 'auto' : 'none',
        touchAction: 'none',
      }}
      onMouseDown={handleMouseDown}
      onMouseMove={handleMouseMove}
      onMouseUp={handleMouseUp}
      onClick={mode === 'point' ? handleClick : mode === 'polygon' ? handlePolygonClick : undefined}
      onDoubleClick={mode === 'polygon' ? handleDoubleClick : undefined}
    >
      {/* ── Bbox preview ── */}
      {bboxPreviewRect && (
        <rect
          x={bboxPreviewRect.x}
          y={bboxPreviewRect.y}
          width={bboxPreviewRect.width}
          height={bboxPreviewRect.height}
          fill="#3b82f6"
          fillOpacity={0.12}
          stroke="#3b82f6"
          strokeWidth={2}
          strokeDasharray="5,3"
        />
      )}

      {/* ── Polygon preview ── */}
      {polyPreviewPoints.length > 0 && (
        <g>
          {/* Vertices */}
          {polyPoints.map((p, i) => (
            <circle
              key={`v-${i}`}
              cx={p.x}
              cy={p.y}
              r={4}
              fill="#3b82f6"
              fillOpacity={0.8}
              stroke="#fff"
              strokeWidth={1}
            />
          ))}
          {/* Lines */}
          {polyPreviewPoints.length > 1 && (
            <polyline
              points={polyPreviewPoints.map((p) => `${p.x},${p.y}`).join(' ')}
              fill="none"
              stroke="#3b82f6"
              strokeWidth={2}
              strokeDasharray="5,3"
            />
          )}
        </g>
      )}

      {/* ── Mode hint text ── */}
      {mode === 'bbox' && (
        <text
          x={12}
          y={20}
          fill="#3b82f6"
          fontSize={12}
          fontWeight={500}
          style={{ pointerEvents: 'none' }}
        >
          拖拽绘制矩形标注
        </text>
      )}
      {mode === 'polygon' && (
        <text
          x={12}
          y={20}
          fill="#3b82f6"
          fontSize={12}
          fontWeight={500}
          style={{ pointerEvents: 'none' }}
        >
          点击添加顶点，双击结束
        </text>
      )}
      {mode === 'point' && (
        <text
          x={12}
          y={20}
          fill="#3b82f6"
          fontSize={12}
          fontWeight={500}
          style={{ pointerEvents: 'none' }}
        >
          点击放置点标注
        </text>
      )}
    </svg>
  )
}

export default React.memo(DrawingCanvas)
