import axios from 'axios'

const apiClient = axios.create({
  baseURL: '/api/v1',
  timeout: 30_000,
  headers: {
    'Content-Type': 'application/json',
  },
})

// Response interceptor: unwrap errors
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response) {
      const { status, data } = error.response
      const detail = data?.detail
      // FastAPI may return detail as string, array (validation errors), or object
      let message: string
      if (typeof detail === 'string') {
        message = detail
      } else if (Array.isArray(detail)) {
        message = detail.map((d: { msg?: string }) => d.msg || JSON.stringify(d)).join('; ')
      } else if (detail && typeof detail === 'object') {
        message = JSON.stringify(detail)
      } else {
        message = data?.message || `请求失败 (${status})`
      }
      return Promise.reject(new Error(message))
    }
    if (error.request) {
      return Promise.reject(new Error('网络连接失败，请检查网络'))
    }
    return Promise.reject(error)
  },
)

export default apiClient
