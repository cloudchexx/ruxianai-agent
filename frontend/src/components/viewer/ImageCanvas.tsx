import React, {
  useState,
  useCallback,
  useRef,
  useEffect,
  forwardRef,
  useImperativeHandle,
} from 'react'
import { clsx } from 'clsx'

export interface ImageCanvasProps {
  imageUrl: string | null
  width?: number | null
  height?: number | null
  view: string
  className?: string
  children?: React.ReactNode
  /** Increment to trigger a view reset (zoom, pan, W/L) */
  resetSignal?: number
}

export interface ImageCanvasHandle {
  resetView: () => void
}

/**
 * W/L range: 0.5–2.5, default 1.0
 * Zoom range: 1–5, default 1
 */
const BRIGHTNESS_MIN = 0.5
const BRIGHTNESS_MAX = 2.5
const CONTRAST_MIN = 0.5
const CONTRAST_MAX = 2.5
const ZOOM_MIN = 1
const ZOOM_MAX = 5
const ZOOM_STEP = 0.1
const WL_SENSITIVITY = 0.008

const ImageCanvas = forwardRef<ImageCanvasHandle, ImageCanvasProps>(
  ({ imageUrl, width, height, view, className, children, resetSignal }, ref) => {
    const [loaded, setLoaded] = useState(false)
    const [error, setError] = useState(false)
    const [naturalDims, setNaturalDims] = useState<{ w: number; h: number } | null>(null)
    const imgRef = useRef<HTMLImageElement | null>(null)
    const containerRef = useRef<HTMLDivElement | null>(null)

    // ── Window/Level state ──
    const [brightness, setBrightness] = useState(1.0)
    const [contrast, setContrast] = useState(1.0)
    const wlIndicatorTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
    const [wlIndicator, setWlIndicator] = useState<{
      brightness: number
      contrast: number
    } | null>(null)
    const wlDragStart = useRef({ x: 0, y: 0 })
    const wlStartRef = useRef({ brightness: 1.0, contrast: 1.0 })
    const [isWLAdjusting, setIsWLAdjusting] = useState(false)

    // ── Zoom / Pan state ──
    const [zoom, setZoom] = useState(1)
    const [pan, setPan] = useState({ x: 0, y: 0 })
    const panDragStart = useRef({ x: 0, y: 0 })
    const panStartRef = useRef({ x: 0, y: 0 })
    const [isPanning, setIsPanning] = useState(false)
    const [zoomIndicator, setZoomIndicator] = useState<number | null>(null)
    const zoomIndicatorTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

    // ── Reset everything ──
    const resetView = useCallback(() => {
      setBrightness(1.0)
      setContrast(1.0)
      setZoom(1)
      setPan({ x: 0, y: 0 })
      setWlIndicator(null)
      setZoomIndicator(null)
    }, [])

    useImperativeHandle(ref, () => ({ resetView }), [resetView])

    // Reset when resetSignal changes
    useEffect(() => {
      if (resetSignal && resetSignal > 0) {
        resetView()
      }
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [resetSignal])

    // Reset on image change
    useEffect(() => {
      setLoaded(false)
      setError(false)
      setNaturalDims(null)
      resetView()
    }, [imageUrl, resetView])

    // ── Image load handlers ──
    const handleLoad = useCallback((e: React.SyntheticEvent<HTMLImageElement>) => {
      const img = e.currentTarget
      setNaturalDims({ w: img.naturalWidth, h: img.naturalHeight })
      setLoaded(true)
      setError(false)
    }, [])

    const handleError = useCallback(() => {
      setError(true)
      setLoaded(false)
    }, [])

    // ── W/L mouse handlers ──
    const showWlIndicator = useCallback((b: number, c: number) => {
      setWlIndicator({ brightness: b, contrast: c })
      if (wlIndicatorTimer.current) clearTimeout(wlIndicatorTimer.current)
      wlIndicatorTimer.current = setTimeout(() => setWlIndicator(null), 1500)
    }, [])

    const showZoomIndicator = useCallback((z: number) => {
      setZoomIndicator(z)
      if (zoomIndicatorTimer.current) clearTimeout(zoomIndicatorTimer.current)
      zoomIndicatorTimer.current = setTimeout(() => setZoomIndicator(null), 1000)
    }, [])

    // ── Mouse handlers on container ──
    const handleMouseDown = useCallback(
      (e: React.MouseEvent<HTMLDivElement>) => {
        // Skip if drawing tool is active (click on SVG)
        if (e.target instanceof Element && e.target.closest('svg')) return

        if (e.shiftKey) {
          // Start W/L adjustment
          setIsWLAdjusting(true)
          wlDragStart.current = { x: e.clientX, y: e.clientY }
          wlStartRef.current = { brightness, contrast }
          e.preventDefault()
          return
        }

        if (zoom > 1) {
          // Start panning
          setIsPanning(true)
          panDragStart.current = { x: e.clientX, y: e.clientY }
          panStartRef.current = { x: pan.x, y: pan.y }
          e.preventDefault()
        }
      },
      [brightness, contrast, zoom, pan],
    )

    const handleMouseMove = useCallback(
      (e: React.MouseEvent<HTMLDivElement>) => {
        if (isWLAdjusting) {
          const dx = e.clientX - wlDragStart.current.x
          const dy = e.clientY - wlDragStart.current.y
          const newContrast = Math.max(
            CONTRAST_MIN,
            Math.min(CONTRAST_MAX, wlStartRef.current.contrast + dx * WL_SENSITIVITY),
          )
          const newBrightness = Math.max(
            BRIGHTNESS_MIN,
            Math.min(BRIGHTNESS_MAX, wlStartRef.current.brightness - dy * WL_SENSITIVITY),
          )
          setContrast(newContrast)
          setBrightness(newBrightness)
          setWlIndicator({ brightness: newBrightness, contrast: newContrast })
        } else if (isPanning) {
          const dx = e.clientX - panDragStart.current.x
          const dy = e.clientY - panDragStart.current.y
          setPan({
            x: panStartRef.current.x + dx,
            y: panStartRef.current.y + dy,
          })
        }
      },
      [isWLAdjusting, isPanning],
    )

    const handleMouseUp = useCallback(() => {
      if (isWLAdjusting) {
        setIsWLAdjusting(false)
        showWlIndicator(brightness, contrast)
      }
      if (isPanning) {
        setIsPanning(false)
      }
    }, [isWLAdjusting, isPanning, brightness, contrast, showWlIndicator])

    // ── Wheel zoom ──
    const handleWheel = useCallback(
      (e: React.WheelEvent<HTMLDivElement>) => {
        // Skip if drawing tool active
        if (e.target instanceof Element && e.target.closest('svg')) return

        e.preventDefault()
        const delta = e.deltaY > 0 ? -ZOOM_STEP : ZOOM_STEP
        const newZoom = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, zoom + delta))
        if (newZoom === zoom) return

        // Zoom centered on mouse position
        const container = containerRef.current
        if (container) {
          const rect = container.getBoundingClientRect()
          const mouseX = e.clientX - rect.left
          const mouseY = e.clientY - rect.top
          const cx = rect.width / 2
          const cy = rect.height / 2
          const scale = newZoom / zoom
          setPan({
            x: (1 - scale) * (mouseX - cx) + scale * pan.x,
            y: (1 - scale) * (mouseY - cy) + scale * pan.y,
          })
        }
        setZoom(newZoom)
        showZoomIndicator(newZoom)
      },
      [zoom, pan, showZoomIndicator],
    )

    // ── Double-click reset ──
    const handleDoubleClick = useCallback(
      (e: React.MouseEvent<HTMLDivElement>) => {
        if (e.target instanceof Element && e.target.closest('svg')) return
        resetView()
      },
      [resetView],
    )

    // ── Cursor ──
    const containerCursor =
      isPanning
        ? 'grabbing'
        : zoom > 1
          ? 'grab'
          : isWLAdjusting
            ? 'crosshair'
            : 'default'

    const hasImage = !!imageUrl && !error

    return (
      <div
        ref={containerRef}
        className={clsx(
          'relative overflow-hidden rounded-lg viewer-bg viewer-border',
          'flex items-center justify-center select-none',
          className,
        )}
        style={
          width && height
            ? { width, height, cursor: containerCursor }
            : { minHeight: 280, cursor: containerCursor }
        }
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onMouseLeave={handleMouseUp}
        onWheel={handleWheel}
        onDoubleClick={handleDoubleClick}
      >
        {/* ── Loading state (skeleton shimmer) ── */}
        {!loaded && !error && imageUrl && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-2">
            <div className="skeleton-shimmer h-full w-full absolute inset-0" />
            <div className="relative z-10 flex flex-col items-center gap-2">
              <div className="h-8 w-8 animate-spin rounded-full border-2 border-blue-400 border-t-transparent" />
              <span className="text-xs text-gray-400">加载中...</span>
            </div>
          </div>
        )}

        {/* ── Error ── */}
        {error && (
          <div className="absolute inset-0 flex flex-col items-center justify-center text-gray-400">
            <svg className="h-10 w-10" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={1}
                d="M12 9v2m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
              />
            </svg>
            <span className="mt-1 text-xs">图像加载失败</span>
          </div>
        )}

        {/* ── Empty ── */}
        {!imageUrl && (
          <div className="flex flex-col items-center justify-center text-gray-400">
            <svg className="h-10 w-10" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={1}
                d="M12 9v2m0 4h.01"
              />
            </svg>
            <span className="mt-1 text-xs">无图像</span>
            <span className="text-[10px]">{view}</span>
          </div>
        )}

        {/* ── Image area with zoom/pan transform ── */}
        {hasImage && (
          <div
            className="absolute inset-0 flex items-center justify-center"
            style={{
              transform: `scale(${zoom}) translate(${pan.x / zoom}px, ${pan.y / zoom}px)`,
              transformOrigin: 'center center',
              willChange: 'transform',
            }}
          >
            <img
              ref={imgRef}
              src={imageUrl!}
              alt={view}
              onLoad={handleLoad}
              onError={handleError}
              className={clsx(
                'max-h-full max-w-full object-contain',
                !loaded && 'opacity-0 absolute',
                loaded && 'opacity-100',
              )}
              style={{
                filter: `brightness(${brightness}) contrast(${contrast})`,
                pointerEvents: 'none',
              }}
              draggable={false}
            />

            {/* ── Overlay layer ── */}
            {loaded && naturalDims && children && (
              <OverlayLayer
                containerRef={imgRef}
                naturalWidth={naturalDims.w}
                naturalHeight={naturalDims.h}
              >
                {children}
              </OverlayLayer>
            )}
          </div>
        )}

        {/* ── W/L indicator (bottom-right) ── */}
        {(wlIndicator || isWLAdjusting) && (
          <div className="animate-fade-in pointer-events-none absolute bottom-2 right-2 z-20 rounded-md bg-black/70 px-2.5 py-1.5 text-xs text-white shadow-lg backdrop-blur-sm">
            <div className="flex items-center gap-3">
              <span>
                W: <strong>{contrast.toFixed(2)}</strong>
              </span>
              <span>
                L: <strong>{brightness.toFixed(2)}</strong>
              </span>
            </div>
          </div>
        )}

        {/* ── Zoom indicator (bottom-center) ── */}
        {zoomIndicator !== null && (
          <div className="animate-fade-in pointer-events-none absolute bottom-2 left-1/2 z-20 -translate-x-1/2 rounded-md bg-black/70 px-2.5 py-1 text-xs font-medium text-white shadow-lg backdrop-blur-sm">
            {(zoomIndicator * 100).toFixed(0)}%
          </div>
        )}

        {/* ── View label (top-left) ── */}
        <div className="pointer-events-none absolute left-2 top-2 z-10 rounded bg-black/50 px-1.5 py-0.5 text-[10px] text-white/80">
          {view}
          {brightness !== 1.0 || contrast !== 1.0 ? ' · WL' : ''}
          {zoom > 1 ? ` · ${(zoom * 100).toFixed(0)}%` : ''}
        </div>
      </div>
    )
  },
)

ImageCanvas.displayName = 'ImageCanvas'

/** Positions a div exactly over the rendered area of an object-contain image. */
function OverlayLayer({
  containerRef,
  naturalWidth,
  naturalHeight,
  children,
}: {
  containerRef: React.RefObject<HTMLImageElement | null>
  naturalWidth: number
  naturalHeight: number
  children: React.ReactNode
}) {
  const [rect, setRect] = useState({ left: 0, top: 0, width: 0, height: 0 })

  useEffect(() => {
    const update = () => {
      const img = containerRef.current
      if (!img) return
      const container = img.parentElement
      if (!container) return
      const cw = container.clientWidth
      const ch = container.clientHeight
      if (cw === 0 || ch === 0) return

      const aspectNatural = naturalWidth / naturalHeight
      const aspectContainer = cw / ch

      let rw: number, rh: number, ox: number, oy: number
      if (aspectNatural > aspectContainer) {
        rw = cw
        rh = cw / aspectNatural
        ox = 0
        oy = (ch - rh) / 2
      } else {
        rh = ch
        rw = ch * aspectNatural
        ox = (cw - rw) / 2
        oy = 0
      }
      setRect({ left: ox, top: oy, width: rw, height: rh })
    }
    update()
    window.addEventListener('resize', update)
    const raf = requestAnimationFrame(update)
    return () => {
      window.removeEventListener('resize', update)
      cancelAnimationFrame(raf)
    }
  }, [containerRef, naturalWidth, naturalHeight])

  if (rect.width === 0 || rect.height === 0) return null

  return (
    <div
      style={{
        position: 'absolute',
        left: rect.left,
        top: rect.top,
        width: rect.width,
        height: rect.height,
        overflow: 'hidden',
      }}
    >
      {children}
    </div>
  )
}

export default React.memo(ImageCanvas)
