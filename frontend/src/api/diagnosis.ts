import apiClient from '@/api/client.ts'
import type { DiagnosisResponse } from '@/types/api.ts'

export async function getDiagnosis(
  studyId: string,
): Promise<DiagnosisResponse> {
  const { data } = await apiClient.get<DiagnosisResponse>(
    `/studies/${studyId}/diagnosis`,
  )
  return data
}

export async function triggerDiagnosis(
  studyId: string,
): Promise<{ id: string; message: string }> {
  const { data } = await apiClient.post<{ id: string; message: string }>(
    `/studies/${studyId}/diagnose`,
  )
  return data
}
