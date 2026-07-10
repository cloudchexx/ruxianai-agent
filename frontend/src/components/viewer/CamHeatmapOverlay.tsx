/**
 * CamHeatmapOverlay — Client-side Canvas-based CAM heatmap renderer.
 *
 * Takes a 19×19 CAM grid, upsamples to image dimensions using bilinear
 * interpolation (Canvas2D API), applies a colormap, and renders as a
 * transparent overlay. Supports configurable opacity, threshold, invert,
 * and ROI marker display.
 *
 * Zero external dependencies — all rendering uses the Canvas 2D API.
 */

import React, { useRef, useEffect, useMemo } from 'react'
import type { CamColormapName } from '@/store/studyStore.ts'
import { createColormap } from './colormap.ts'

// ─── Props ───────────────────────────────────────────────────────────────────

export interface SsimScoresData {
  scores: number[]
  patch_count: number
}

export interface CamHeatmapOverlayProps {
  /** Raw CAM data for *this* image view (one entry from CamDataResponse.cam) */
  camGrid: number[][] | null
  /** Image natural pixel dimensions */
  imageWidth: number
  imageHeight: number

  /** Display settings */
  opacity: number
  colormap: CamColormapName
  threshold: number
  invert: boolean

  /** ROI markers */
  showRoiMarkers: boolean
  /** ROI coordinates for this view (from roi_coords in CamDataResponse) */
  roiCoord?: [number, number] | null
  /** ROI activation label to display */
  roiLabel?: string | null

  /** SSIM overlay display */
  showSsim?: boolean
  /** SSIM scores data (asymmetry_score + per-patch SSIM) */
  ssimScores?: SsimScoresData | null
  /** Overall asymmetry score */
  asymmetryScore?: number
}

// ─── Cached colormap textures ────────────────────────────────────────────────

const colormapCache = new Map<CamColormapName, Uint8ClampedArray>()

function getColormap(name: CamColormapName): Uint8ClampedArray {
  let lut = colormapCache.get(name)
  if (!lut) {
    lut = createColormap(name)
    colormapCache.set(name, lut)
  }
  return lut
}

// ─── Canvas size cap for performance ─────────────────────────────────────────

function cappedSize(w: number, h: number, maxPixels = 2_000_000): [number, number] {
  const total = w * h
  if (total <= maxPixels) return [w, h]
  const scale = Math.sqrt(maxPixels / total)
  return [Math.round(w * scale), Math.round(h * scale)]
}

// ─── Component ───────────────────────────────────────────────────────────────

const CamHeatmapOverlay: React.FC<CamHeatmapOverlayProps> = ({
  camGrid,
  imageWidth,
  imageHeight,
  opacity,
  colormap: colormapName,
  threshold,
  invert,
  showRoiMarkers,
  roiCoord,
  roiLabel,
  showSsim = false,
  ssimScores,
  asymmetryScore,
}) => {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const overlayRef = useRef<HTMLDivElement>(null)

  // Compute capped internal resolution once
  const [cW, cH] = useMemo(
    () => (imageWidth > 0 && imageHeight > 0 ? cappedSize(imageWidth, imageHeight) : [0, 0]),
    [imageWidth, imageHeight],
  )

  // Get cached colormap LUT
  const lut = useMemo(() => getColormap(colormapName), [colormapName])

  // ── Main render effect ──────────────────────────────────────────────────
  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas || !camGrid || cW === 0 || cH === 0) return

    const ctx = canvas.getContext('2d')
    if (!ctx) return

    // Set canvas internal resolution
    canvas.width = cW
    canvas.height = cH

    const camRows = camGrid.length
    const camCols = camGrid[0]?.length ?? 0
    if (camRows === 0 || camCols === 0) return

    // ── Step 1: Build 19×19 grayscale source ──
    const srcCanvas = document.createElement('canvas')
    srcCanvas.width = camCols
    srcCanvas.height = camRows
    const srcCtx = srcCanvas.getContext('2d')!
    const srcImageData = srcCtx.createImageData(camCols, camRows)

    for (let y = 0; y < camRows; y++) {
      for (let x = 0; x < camCols; x++) {
        const raw = camGrid[y]?.[x] ?? 0
        const val = invert ? 1 - raw : raw
        const gray = Math.max(0, Math.min(255, Math.round(val * 255)))
        const idx = (y * camCols + x) * 4
        srcImageData.data[idx] = gray
        srcImageData.data[idx + 1] = gray
        srcImageData.data[idx + 2] = gray
        srcImageData.data[idx + 3] = 255
      }
    }
    srcCtx.putImageData(srcImageData, 0, 0)

    // ── Step 2: Upsample via Canvas2D bilinear filtering ──
    const upCanvas = document.createElement('canvas')
    upCanvas.width = cW
    upCanvas.height = cH
    const upCtx = upCanvas.getContext('2d')!
    upCtx.imageSmoothingEnabled = true
    upCtx.drawImage(srcCanvas, 0, 0, cW, cH)

    // ── Step 3: Apply colormap + threshold + opacity ──
    const dstImageData = upCtx.getImageData(0, 0, cW, cH)
    const { data } = dstImageData

    for (let i = 0; i < data.length; i += 4) {
      const gray = data[i] // R=G=B since grayscale
      const camVal = gray / 255
      const lutIdx = Math.round(camVal * 255) * 4

      if (camVal < threshold) {
        data[i + 3] = 0 // fully transparent
      } else {
        data[i] = lut[lutIdx]
        data[i + 1] = lut[lutIdx + 1]
        data[i + 2] = lut[lutIdx + 2]
        data[i + 3] = Math.round(opacity * 255)
      }
    }
    upCtx.putImageData(dstImageData, 0, 0)

    // ── Step 4: Render to visible canvas ──
    ctx.clearRect(0, 0, cW, cH)
    ctx.drawImage(upCanvas, 0, 0)

    // ── Step 5: ROI markers ──
    if (showRoiMarkers && roiCoord) {
      const [cy, cx] = roiCoord // NOTE: backend returns [y, x]
      // Upscale to canvas internal size
      const rx = (cx / imageWidth) * cW
      const ry = (cy / imageHeight) * cH
      const roiSize = Math.max(12, Math.min(cW, cH) * 0.04)

      // Crosshair
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.9)'
      ctx.lineWidth = 1.5
      ctx.beginPath()
      ctx.arc(rx, ry, roiSize, 0, Math.PI * 2)
      ctx.stroke()

      ctx.strokeStyle = 'rgba(255, 80, 80, 0.9)'
      ctx.lineWidth = 2
      ctx.beginPath()
      ctx.moveTo(rx - roiSize * 1.2, ry)
      ctx.lineTo(rx + roiSize * 1.2, ry)
      ctx.moveTo(rx, ry - roiSize * 1.2)
      ctx.lineTo(rx, ry + roiSize * 1.2)
      ctx.stroke()

      // Label
      if (roiLabel) {
        ctx.fillStyle = 'rgba(255, 255, 255, 0.95)'
        ctx.font = `bold ${Math.max(11, Math.min(cW, cH) * 0.018)}px sans-serif`
        ctx.textAlign = 'center'
        ctx.textBaseline = 'bottom'
        // Background
        const metrics = ctx.measureText(roiLabel)
        const labelW = metrics.width + 8
        const labelH = Math.max(11, Math.min(cW, cH) * 0.018) + 6
        const lx = rx - labelW / 2
        const ly = ry - roiSize * 1.4 - labelH
        ctx.fillStyle = 'rgba(0, 0, 0, 0.6)'
        ctx.fillRect(lx, ly, labelW, labelH)
        ctx.fillStyle = 'rgba(255, 255, 255, 0.95)'
        ctx.fillText(roiLabel, rx, ly + labelH - 3)
      }
    }

    // ── Step 6: SSIM overlay (bottom-left text) ──
    if (showSsim && ssimScores && ssimScores.scores.length > 0) {
      const fontSize = Math.max(10, Math.min(cW, cH) * 0.016)
      const lineH = fontSize + 4
      const pad = 8
      const boxW = 160
      const numLines = 2
      const boxH = pad * 2 + lineH * numLines

      // Semi-transparent background
      ctx.fillStyle = 'rgba(0, 0, 0, 0.65)'
      ctx.fillRect(0, cH - boxH, boxW, boxH)

      ctx.textAlign = 'left'
      ctx.textBaseline = 'top'

      // Asymmetry score
      ctx.fillStyle = '#facc15' // amber-400
      ctx.font = `bold ${fontSize}px sans-serif`
      const asymLabel = asymmetryScore != null
        ? `Asymmetry: ${asymmetryScore.toFixed(4)}`
        : 'Asymmetry: N/A'
      ctx.fillText(asymLabel, pad, cH - boxH + pad)

      // SSIM grid summary
      ctx.fillStyle = 'rgba(255, 255, 255, 0.85)'
      ctx.font = `${fontSize}px sans-serif`
      const scores = ssimScores.scores
      const minS = Math.min(...scores)
      const maxS = Math.max(...scores)
      const meanS = scores.reduce((a, b) => a + b, 0) / scores.length
      ctx.fillText(
        `SSIM: ${meanS.toFixed(4)} [${minS.toFixed(3)}–${maxS.toFixed(3)}]  (${scores.length} patches)`,
        pad,
        cH - boxH + pad + lineH,
      )
    }
  }, [camGrid, imageWidth, imageHeight, opacity, lut, threshold, invert, showRoiMarkers, roiCoord, roiLabel, showSsim, ssimScores, asymmetryScore, cW, cH])

  // ── Empty renders ──
  if (!camGrid || imageWidth === 0 || imageHeight === 0) {
    return null
  }

  return (
    <div
      ref={overlayRef}
      style={{
        position: 'absolute',
        inset: 0,
        width: '100%',
        height: '100%',
        overflow: 'hidden',
        pointerEvents: 'none',
      }}
    >
      <canvas
        ref={canvasRef}
        style={{
          display: 'block',
          width: '100%',
          height: '100%',
        }}
      />
    </div>
  )
}

export default React.memo(CamHeatmapOverlay)
