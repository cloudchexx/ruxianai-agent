import { useEffect, useRef, useCallback } from 'react'
import { StudyWebSocket } from '@/api/ws.ts'
import { useStudyStore } from '@/store/studyStore.ts'
import type { WsEvent } from '@/types/api.ts'

export function useWebSocket(studyId: string | null) {
  const wsRef = useRef<StudyWebSocket | null>(null)
  const addAnnotation = useStudyStore((s) => s.addAnnotation)
  const updateAnnotation = useStudyStore((s) => s.updateAnnotation)
  const removeAnnotation = useStudyStore((s) => s.removeAnnotation)
  const fetchStudy = useStudyStore((s) => s.fetchStudy)

  const handleEvent = useCallback(
    (event: WsEvent) => {
      const payload = event.payload
      switch (event.type) {
        case 'diagnosis.progress':
          // Backend: {stage: string, progress: number}
          break
        case 'diagnosis.completed':
          // Backend: {diagnosis_id: string} — refresh study to get fresh diagnosis
          if (studyId) {
            fetchStudy(studyId)
          }
          break
        case 'annotation.created':
          // Backend: {annotation_id: string, annotation: AnnotationResponse}
          addAnnotation((payload as any).annotation)
          break
        case 'annotation.updated':
          // Backend: {annotation_id: string, changes: Partial<AnnotationResponse>}
          updateAnnotation(
            (payload as any).annotation_id,
            (payload as any).changes,
          )
          break
        case 'annotation.deleted':
          // Backend: {annotation_id: string}
          removeAnnotation((payload as any).annotation_id)
          break
        default:
          break
      }
    },
    [addAnnotation, updateAnnotation, removeAnnotation, fetchStudy, studyId],
  )

  useEffect(() => {
    if (!studyId) {
      return
    }

    wsRef.current = new StudyWebSocket(studyId, handleEvent)

    return () => {
      if (wsRef.current) {
        wsRef.current.close()
        wsRef.current = null
      }
    }
  }, [studyId, handleEvent])

  return wsRef
}
