import { create } from 'zustand'
import { getStudy } from '@/api/studies.ts'
import type {
  StudyDetailResponse,
  AnnotationResponse,
  DiagnosisResponse,
} from '@/types/api.ts'
import {
  DEMO_STUDY,
  DEMO_ANNOTATIONS,
  DEMO_DIAGNOSIS,
} from '@/utils/demoData'

export type CamColormapName = 'jet' | 'viridis' | 'hot' | 'inferno' | 'turbo'

interface StudyStore {
  // State
  currentStudyId: string | null
  study: StudyDetailResponse | null
  annotations: AnnotationResponse[]
  selectedAnnotationId: string | null
  diagnosis: DiagnosisResponse | null
  loading: boolean
  error: string | null
  /** Currently selected drawing tool (null = pointer/select mode) */
  activeTool: string | null
  /** Whether the CAM heatmap overlay is enabled */
  showHeatmap: boolean
  /** Demo mode flag — shows walkthrough content when active */
  isDemoMode: boolean

  // CAM heatmap settings
  camOpacity: number
  camColormap: CamColormapName
  camThreshold: number
  camInverted: boolean
  camShowRoi: boolean
  camShowSsim: boolean

  // Actions
  setCurrentStudy: (studyId: string | null) => void
  fetchStudy: (studyId: string) => Promise<void>
  addAnnotation: (annotation: AnnotationResponse) => void
  updateAnnotation: (id: string, changes: Partial<AnnotationResponse>) => void
  removeAnnotation: (id: string) => void
  selectAnnotation: (id: string | null) => void
  setDiagnosis: (diagnosis: DiagnosisResponse | null) => void
  setActiveTool: (tool: string | null) => void
  toggleHeatmap: () => void
  setCamOpacity: (opacity: number) => void
  setCamColormap: (colormap: CamColormapName) => void
  setCamThreshold: (threshold: number) => void
  setCamInverted: (inverted: boolean) => void
  setCamShowRoi: (show: boolean) => void
  setCamShowSsim: (show: boolean) => void
  /** Toggle demo mode on/off */
  setDemoMode: (enabled: boolean) => void
  /** Load demo study data into the store */
  loadDemoStudy: () => void
  reset: () => void
}

const initialState = {
  currentStudyId: null,
  study: null,
  annotations: [],
  selectedAnnotationId: null,
  diagnosis: null,
  loading: false,
  error: null,
  activeTool: null,
  showHeatmap: false,
  isDemoMode: false,

  camOpacity: 0.6,
  camColormap: 'jet' as CamColormapName,
  camThreshold: 0.3,
  camInverted: false,
  camShowRoi: true,
  camShowSsim: false,
}

export const useStudyStore = create<StudyStore>((set) => ({
  ...initialState,

  setCurrentStudy: (studyId) => {
    set({ currentStudyId: studyId })
  },

  fetchStudy: async (studyId) => {
    set({ loading: true, error: null, currentStudyId: studyId })
    try {
      const study = await getStudy(studyId)
      set({
        study,
        annotations: study.annotations ?? [],
        diagnosis: study.diagnosis ?? null,
        loading: false,
      })
    } catch (err) {
      const message = err instanceof Error ? err.message : '加载检查失败'
      set({ loading: false, error: message })
    }
  },

  addAnnotation: (annotation) => {
    set((state) => ({
      annotations: [...state.annotations, annotation],
    }))
  },

  updateAnnotation: (id, changes) => {
    set((state) => ({
      annotations: state.annotations.map((a) =>
        a.id === id ? { ...a, ...changes } : a,
      ),
    }))
  },

  removeAnnotation: (id) => {
    set((state) => ({
      annotations: state.annotations.filter((a) => a.id !== id),
      selectedAnnotationId:
        state.selectedAnnotationId === id ? null : state.selectedAnnotationId,
    }))
  },

  selectAnnotation: (id) => {
    set({ selectedAnnotationId: id })
  },

  setDiagnosis: (diagnosis) => {
    set({ diagnosis })
  },

  setDemoMode: (enabled) => {
    set({ isDemoMode: enabled })
  },

  loadDemoStudy: () => {
    set({
      currentStudyId: DEMO_STUDY.id,
      study: DEMO_STUDY,
      annotations: DEMO_ANNOTATIONS,
      selectedAnnotationId: null,
      diagnosis: DEMO_DIAGNOSIS,
      loading: false,
      error: null,
      activeTool: null,
      showHeatmap: false,
    })
  },

  setActiveTool: (tool) => {
    // Selecting a drawing tool turns off heatmap
    set({ activeTool: tool, showHeatmap: tool !== null ? false : undefined })
  },

  toggleHeatmap: () => {
    set((state) => ({
      showHeatmap: !state.showHeatmap,
      // Turning on heatmap deselects active drawing tool
      activeTool: state.showHeatmap ? state.activeTool : null,
    }))
  },

  setCamOpacity: (opacity) => {
    set({ camOpacity: Math.max(0, Math.min(1, opacity)) })
  },
  setCamColormap: (colormap) => {
    set({ camColormap: colormap })
  },
  setCamThreshold: (threshold) => {
    set({ camThreshold: Math.max(0, Math.min(1, threshold)) })
  },
  setCamInverted: (inverted) => {
    set({ camInverted: inverted })
  },
  setCamShowRoi: (show) => {
    set({ camShowRoi: show })
  },
  setCamShowSsim: (show) => {
    set({ camShowSsim: show })
  },

  reset: () => {
    set({ ...initialState })
  },
}))
