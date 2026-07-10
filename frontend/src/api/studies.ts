import apiClient from '@/api/client.ts'
import type {
  StudyListItem,
  StudyDetailResponse,
  StudyUploadResponse,
  PaginatedResponse,
  StudyListParams,
} from '@/types/api.ts'

export async function listStudies(
  params: StudyListParams = {},
): Promise<PaginatedResponse<StudyListItem>> {
  const { data } = await apiClient.get<PaginatedResponse<StudyListItem>>(
    '/studies',
    { params },
  )
  return data
}

export async function getStudy(
  studyId: string,
): Promise<StudyDetailResponse> {
  const { data } = await apiClient.get<StudyDetailResponse>(
    `/studies/${studyId}`,
  )
  return data
}

export async function uploadStudy(
  formData: FormData,
): Promise<StudyUploadResponse> {
  // Use raw fetch for multipart uploads — Vite's http-proxy does not
  // reliably forward multipart/form-data request bodies to remote
  // HTTPS targets, and axios may re-process the FormData incorrectly.
  const url = import.meta.env.DEV
    ? 'https://u528859-78351e099688.westd.seetacloud.com:8443/api/v1/studies/upload'
    : '/api/v1/studies/upload'

  const resp = await fetch(url, { method: 'POST', body: formData })
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}))
    const detail = body?.detail
    const msg = Array.isArray(detail)
      ? detail.map((d: { msg?: string }) => d.msg || '').join('; ')
      : typeof detail === 'string' ? detail : `上传失败 (${resp.status})`
    throw new Error(msg)
  }
  return resp.json()
}
