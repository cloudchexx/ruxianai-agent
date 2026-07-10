import apiClient from './client'
import type {
  ReportGenerateRequest,
  ReportUpdateRequest,
  ReportStatusUpdate,
  ReportResponse,
} from '@/types/api'

export async function generateReport(
  studyId: string,
  data: ReportGenerateRequest,
): Promise<ReportResponse> {
  const res = await apiClient.post<ReportResponse>(
    `/studies/${studyId}/reports/generate`,
    data,
  )
  return res.data
}

export async function getReport(
  studyId: string,
): Promise<ReportResponse> {
  const res = await apiClient.get<ReportResponse>(
    `/studies/${studyId}/reports`,
  )
  return res.data
}

export async function updateReport(
  studyId: string,
  data: ReportUpdateRequest,
): Promise<ReportResponse> {
  const res = await apiClient.put<ReportResponse>(
    `/studies/${studyId}/reports`,
    data,
  )
  return res.data
}

export async function updateReportStatus(
  studyId: string,
  data: ReportStatusUpdate,
): Promise<ReportResponse> {
  const res = await apiClient.patch<ReportResponse>(
    `/studies/${studyId}/reports/status`,
    data,
  )
  return res.data
}
