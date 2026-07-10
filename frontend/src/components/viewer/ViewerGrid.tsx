import React, { useCallback, useMemo } from 'react'
import { clsx } from 'clsx'
import ImageCanvas from '@/components/viewer/ImageCanvas.tsx'
import AnnotationOverlay from '@/components/annotations/AnnotationOverlay.tsx'
import DrawingCanvas from '@/components/tools/DrawingCanvas.tsx'
import CamHeatmapOverlay from '@/components/viewer/CamHeatmapOverlay.tsx'
import CamControls from '@/components/tools/CamControls.tsx'
import { getImageRenderUrl } from '@/api/images.ts'
import type {
  ImageResponse,
  AnnotationResponse,
  MammoView,
  CamDataResponse,
} from '@/types/api.ts'
import type { CamColormapName } from '@/store/studyStore.ts'

// ─── View definitions ────────────────────────────────────────────────────────

const VIEWPORTS: Array<{ view: MammoView; label: string }> = [
  { view: 'L-CC', label: 'L-CC' },
  { view: 'R-CC', label: 'R-CC' },
  { view: 'L-MLO', label: 'L-MLO' },
  { view: 'R-MLO', label: 'R-MLO' },
]

// ─── Props ───────────────────────────────────────────────────────────────────

export interface ViewerGridProps {
  images: ImageResponse[]
  annotations: AnnotationResponse[]
  selectedAnnotationId?: string | null
  activeTool: string | null
  showHeatmap: boolean
  onSelectAnnotation: (id: string) => void
  onDrawingComplete: (
    imageId: string,
    geometry: { type: 'bbox' | 'polygon' | 'point'; coordinates: Record<string, unknown> },
  ) => void

  // ── Client-side CAM data ──
  /** Map of imageId → CamDataResponse fetched by the parent */
  camDataMap?: Record<string, CamDataResponse>
  /** CAM display settings */
  camOpacity?: number
  camColormap?: CamColormapName
  camThreshold?: number
  camInverted?: boolean
  camShowRoi?: boolean
  camShowSsim?: boolean
  /** Callbacks for CAM control changes */
  onCamOpacityChange?: (v: number) => void
  onCamColormapChange?: (v: CamColormapName) => void
  onCamThresholdChange?: (v: number) => void
  onCamInvertToggle?: () => void
  onCamShowRoiToggle?: () => void
  onCamShowSsimToggle?: () => void
  /** Increment to trigger canvas view reset */
  resetSignal?: number
}

// ─── Helpers ─────────────────────────────────────────────────────────────────

/**
 * Extract the per-view CAM grid from CamDataResponse for a given image.
 * CAM data is stored per-view key in `cam` (e.g. { "L-MLO": [...], "R-MLO": [...] }).
 * We use the image's view field to look up the correct grid.
 */
function getCamGridForView(
  camData: CamDataResponse | undefined,
  view: string,
): number[][] | null {
  if (!camData) return null
  // Direct view match
  if (camData.cam[view]) return camData.cam[view]
  // Try short match (e.g. "ML" → "L-MLO")
  for (const [key, grid] of Object.entries(camData.cam)) {
    if (key.includes(view.replace(/[LR]-/, '')) || view.includes(key.replace(/[LR]-/, ''))) {
      return grid
    }
  }
  return null
}

/** Extract ROI coordinate for a specific view */
function getRoiForView(
  camData: CamDataResponse | undefined,
  view: string,
): [number, number] | null {
  if (!camData?.roi_coords) return null
  const coord = camData.roi_coords[view]
  if (coord) return coord
  // Try short match fallback
  for (const [key, val] of Object.entries(camData.roi_coords)) {
    if (key.includes(view.replace(/[LR]-/, '')) || view.includes(key.replace(/[LR]-/, ''))) {
      return val
    }
  }
  return null
}

// ─── Component ───────────────────────────────────────────────────────────────

const ViewerGrid: React.FC<ViewerGridProps> = ({
  images,
  annotations,
  selectedAnnotationId,
  activeTool,
  showHeatmap,
  onSelectAnnotation,
  onDrawingComplete,

  // CAM data
  camDataMap = {},
  camOpacity = 0.6,
  camColormap = 'jet',
  camThreshold = 0.3,
  camInverted = false,
  camShowRoi = true,
  camShowSsim = false,
  onCamOpacityChange,
  onCamColormapChange,
  onCamThresholdChange,
  onCamInvertToggle,
  onCamShowRoiToggle,
  onCamShowSsimToggle,
  resetSignal,
}) => {
  const gridCell = useCallback(
    (view: MammoView, label: string, _index: number) => {
      const image = images.find((i) => i.view === view)
      const imageId = image?.id ?? null
      const imgW = image?.width ?? 0
      const imgH = image?.height ?? 0

      // Determine if we have client-side CAM data for this image
      const camData = imageId ? camDataMap[imageId] : undefined
      const camGrid = getCamGridForView(camData, view)
      const hasValidCamGrid = camGrid != null &&
        Array.isArray(camGrid) &&
        camGrid.length > 0 &&
        camGrid[0] != null &&
        camGrid[0].length > 0

      // Build image URL
      // - When client CAM data IS available: base URL (client-side overlay handles rendering)
      // - When showHeatmap but NO client CAM data: append &overlays=heatmap for server-side PNG fallback
      const baseUrl = imageId ? getImageRenderUrl(imageId) : null
      const imageUrl = baseUrl && showHeatmap && !hasValidCamGrid
        ? baseUrl + '&overlays=heatmap'
        : baseUrl

      // Annotations belonging to this image
      const imageAnnotations = imageId
        ? annotations.filter((a) => a.image_id === imageId)
        : []

      // ROI for this view
      const roiCoord = getRoiForView(camData, view)
      const roiLabel =
        camGrid && camData
          ? `CAM: ${camData.asymmetry_score.toFixed(3)}`
          : null
      // SSIM scores from CAM data
      const ssimScores =
        camData?.ssim_scores ?? null
      const asymmetryScore =
        camData?.asymmetry_score ?? undefined

      return (
        <div
          key={view}
          className="relative flex flex-col"
        >
          {/* View label header */}
          <div className="mb-1 flex items-center justify-between">
            <span className="text-xs font-semibold text-secondary">{label}</span>
            {image && (
              <span className="text-[10px] text-muted">
                {imgW}×{imgH}
              </span>
            )}
          </div>

          {/* Image canvas with overlays */}
          <ImageCanvas
            imageUrl={imageUrl}
            view={view}
            className="flex-1"
            resetSignal={resetSignal}
          >
            {/* Client-side CAM heatmap (always rendered when showHeatmap is true) */}
            {showHeatmap && (
              <CamHeatmapOverlay
                camGrid={camGrid}
                imageWidth={imgW}
                imageHeight={imgH}
                opacity={camOpacity}
                colormap={camColormap}
                threshold={camThreshold}
                invert={camInverted}
                showRoiMarkers={camShowRoi}
                roiCoord={roiCoord}
                roiLabel={roiLabel}
                showSsim={camShowSsim}
                ssimScores={ssimScores}
                asymmetryScore={asymmetryScore}
              />
            )}

            {/* Annotation overlay */}
            <AnnotationOverlay
              annotations={imageAnnotations}
              selectedId={selectedAnnotationId}
              imageWidth={imgW}
              imageHeight={imgH}
              onSelect={onSelectAnnotation}
            />

            {/* Drawing canvas */}
            <DrawingCanvas
              width={imgW}
              height={imgH}
              mode={activeTool as 'bbox' | 'polygon' | 'point' | null}
              onComplete={(geometry) => {
                if (imageId) {
                  onDrawingComplete(imageId, geometry)
                }
              }}
            />
          </ImageCanvas>
        </div>
      )
    },
    [
      images,
      annotations,
      selectedAnnotationId,
      activeTool,
      showHeatmap,
      onSelectAnnotation,
      onDrawingComplete,
      camDataMap,
      camOpacity,
      camColormap,
      camThreshold,
      camInverted,
      camShowRoi,
      camShowSsim,
    ],
  )

  // Determine if ANY view has valid client-side CAM data (controls only useful when there is at least one)
  const hasAnyClientCam = useMemo(() => {
    return VIEWPORTS.some(({ view }) => {
      const image = images.find((i) => i.view === view)
      if (!image?.id) return false
      const camData = camDataMap[image.id]
      const grid = getCamGridForView(camData, view)
      return grid != null &&
        Array.isArray(grid) &&
        grid.length > 0 &&
        grid[0] != null &&
        grid[0].length > 0
    })
  }, [images, camDataMap])

  return (
    <div className="relative grid grid-cols-1 gap-4 sm:grid-cols-2">
      {VIEWPORTS.map((vp, i) => gridCell(vp.view, vp.label, i))}

      {/* Floating CAM controls — visible whenever heatmap is active. Controls affect client CAM overlay when data is loaded; server-side PNG provides heatmap when CAM data is not yet available. */}
      {showHeatmap && (
        <CamControls
          opacity={camOpacity}
          colormap={camColormap}
          threshold={camThreshold}
          inverted={camInverted}
          showRoi={camShowRoi}
          showSsim={camShowSsim}
          onOpacityChange={onCamOpacityChange ?? (() => {})}
          onColormapChange={onCamColormapChange ?? (() => {})}
          onThresholdChange={onCamThresholdChange ?? (() => {})}
          onInvertToggle={onCamInvertToggle ?? (() => {})}
          onShowRoiToggle={onCamShowRoiToggle ?? (() => {})}
          onShowSsimToggle={onCamShowSsimToggle ?? (() => {})}
        />
      )}
    </div>
  )
}

export default React.memo(ViewerGrid)
