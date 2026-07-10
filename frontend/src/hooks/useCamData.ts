/**
 * useCamData — React Query hook for fetching CAM heatmap data per image.
 *
 * Calls GET /api/v1/images/{imageId}/cam-data and caches the result.
 * The hook is disabled when imageId is null or empty.
 */

import { useQuery } from '@tanstack/react-query'
import { getCamData } from '@/api/images.ts'
import type { CamDataResponse } from '@/types/api.ts'

interface UseCamDataResult {
  cam: CamDataResponse | undefined
  isLoading: boolean
  error: Error | null
}

/**
 * Fetch CAM data for a single image, keyed by imageId.
 * @param imageId  The image UUID (nullable — query is disabled when null)
 */
export function useCamData(imageId: string | null): UseCamDataResult {
  const { data, isLoading, error } = useQuery<CamDataResponse, Error>({
    queryKey: ['camData', imageId],
    queryFn: () => getCamData(imageId!),
    enabled: !!imageId,
    staleTime: 5 * 60 * 1000, // 5 minutes
    retry: 1,
  })

  return { cam: data, isLoading, error: error ?? null }
}
