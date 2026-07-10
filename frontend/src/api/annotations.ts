import apiClient from '@/api/client.ts'
import type {
  AnnotationResponse,
  AnnotationCreate,
  AnnotationUpdate,
} from '@/types/api.ts'

export async function getAnnotation(
  id: string,
): Promise<AnnotationResponse> {
  const { data } = await apiClient.get<AnnotationResponse>(
    `/annotations/${id}`,
  )
  return data
}

export async function createAnnotation(
  payload: AnnotationCreate,
): Promise<AnnotationResponse> {
  const { data } = await apiClient.post<AnnotationResponse>(
    '/annotations',
    payload,
  )
  return data
}

export async function updateAnnotation(
  id: string,
  payload: AnnotationUpdate,
): Promise<AnnotationResponse> {
  const { data } = await apiClient.put<AnnotationResponse>(
    `/annotations/${id}`,
    payload,
  )
  return data
}

export async function updateAnnotationStatus(
  id: string,
  status: 'confirmed' | 'rejected',
): Promise<AnnotationResponse> {
  const { data } = await apiClient.patch<AnnotationResponse>(
    `/annotations/${id}/status`,
    { status },
  )
  return data
}

export async function deleteAnnotation(id: string): Promise<void> {
  await apiClient.delete(`/annotations/${id}`)
}
