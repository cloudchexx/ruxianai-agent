import type { WsEvent } from '@/types/api.ts'

export type WsEventHandler = (event: WsEvent) => void

const RECONNECT_DELAY_MS = 3_000
const MAX_RECONNECT_ATTEMPTS = 10

export class StudyWebSocket {
  private ws: WebSocket | null = null
  private studyId: string
  private onEvent: WsEventHandler
  private reconnectAttempts = 0
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null
  private closed = false

  constructor(studyId: string, onEvent: WsEventHandler) {
    this.studyId = studyId
    this.onEvent = onEvent
    this.connect()
  }

  private get url(): string {
    // In dev mode, connect directly to the remote server (Vite proxy
    // cannot reliably proxy WebSocket connections to remote hosts).
    const isDev = import.meta.env.DEV
    if (isDev) {
      return `wss://u528859-78351e099688.westd.seetacloud.com:8443/ws/sessions/${this.studyId}`
    }
    const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
    return `${protocol}//${location.host}/ws/sessions/${this.studyId}`
  }

  private connect(): void {
    if (this.closed) return

    this.ws = new WebSocket(this.url)

    this.ws.onopen = () => {
      this.reconnectAttempts = 0
    }

    this.ws.onmessage = (msg: MessageEvent) => {
      try {
        const parsed = JSON.parse(msg.data)
        // Backend sends {"event": "annotation.created", "data": {...}}
        // Normalise to frontend WsEvent {type, study_id, payload}
        const event: WsEvent = {
          type: parsed.event,
          study_id: this.studyId,
          payload: parsed.data ?? {},
        }
        this.onEvent(event)
      } catch {
        console.warn('[WS] Failed to parse message:', msg.data)
      }
    }

    this.ws.onclose = () => {
      if (!this.closed) {
        this.scheduleReconnect()
      }
    }

    this.ws.onerror = () => {
      // onclose will fire after this
    }
  }

  private scheduleReconnect(): void {
    if (this.closed || this.reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
      return
    }
    this.reconnectAttempts++
    this.reconnectTimer = setTimeout(() => {
      this.connect()
    }, RECONNECT_DELAY_MS * Math.min(this.reconnectAttempts, 5))
  }

  send(data: unknown): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(data))
    }
  }

  close(): void {
    this.closed = true
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer)
      this.reconnectTimer = null
    }
    if (this.ws) {
      this.ws.onclose = null
      this.ws.close()
      this.ws = null
    }
  }
}
