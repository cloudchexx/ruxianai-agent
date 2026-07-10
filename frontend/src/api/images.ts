/**
 * Image API helpers.
 * The backend `/api/v1/images/{image_id}/render` endpoint returns a PNG.
 * `/api/v1/images/{image_id}/cam-data` returns raw CAM heatmap data.
 */

import client from '@/api/client.ts'
import type { CamDataResponse } from '@/types/api.ts'

export function getImageRenderUrl(imageId: string, width = 800): string {
  return `/api/v1/images/${imageId}/render?format=png&width=${width}`
}

/**
 * Fetch the 19×19 CAM heatmap data for a given image.
 * Returns raw scores, asymmetry, SSIM patches, and ROI coordinates.
 */
export async function getCamData(imageId: string): Promise<CamDataResponse> {
  const { data } = await client.get<CamDataResponse>(`/images/${imageId}/cam-data`)
  return data
}
