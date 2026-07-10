import apiClient from './client'
import type { ChatRequest, ChatResponse, ConversationSession } from '@/types/api'

export async function sendMessage(
  studyId: string,
  data: ChatRequest,
): Promise<ChatResponse> {
  const res = await apiClient.post<ChatResponse>(
    `/studies/${studyId}/chat`,
    data,
  )
  return res.data
}

export async function getConversations(
  studyId: string,
  sessionId?: string,
): Promise<ConversationSession[]> {
  const params = sessionId ? { session_id: sessionId } : {}
  const res = await apiClient.get<ConversationSession[]>(
    `/studies/${studyId}/conversations`,
    { params },
  )
  return res.data
}

export async function deleteConversation(
  studyId: string,
  sessionId: string,
): Promise<void> {
  await apiClient.delete(`/studies/${studyId}/conversations/${sessionId}`)
}

// ─── SSE Streaming ─────────────────────────────────────────────────────

export interface SSEStatusEvent {
  type: 'status'
  step: number
  message: string
}

export interface SSETextEvent {
  type: 'text'
  content: string
}

export interface SSEToolCallEvent {
  type: 'tool_call'
  name: string
  args: Record<string, unknown>
}

export interface SSEDoneEvent {
  type: 'done'
  actions: Array<{ tool: string; args: Record<string, unknown>; status: string }>
  guardrail_hit: boolean
}

export type SSEEvent = SSEStatusEvent | SSETextEvent | SSEToolCallEvent | SSEDoneEvent

/**
 * Send a chat message via SSE streaming.
 *
 * Uses raw `fetch()` (not axios) because SSE requires ReadableStream
 * consumption that axios doesn't support well.
 *
 * @returns An async generator that yields SSEEvent objects as they arrive.
 */
export async function* sendMessageStream(
  studyId: string,
  data: ChatRequest,
): AsyncGenerator<SSEEvent> {
  const response = await fetch(`/api/v1/studies/${studyId}/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })

  if (!response.ok) {
    let errorMsg = `请求失败 (${response.status})`
    try {
      const errBody = await response.json()
      errorMsg = errBody.detail ?? errorMsg
    } catch {
      // ignore parse failure
    }
    throw new Error(errorMsg)
  }

  const reader = response.body!.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })

    // Split on newlines and process complete SSE data lines
    const lines = buffer.split('\n')
    // Keep the last (possibly incomplete) line in the buffer
    buffer = lines.pop() ?? ''

    for (const line of lines) {
      if (line.startsWith('data: ')) {
        const payload = line.slice(6).trim()
        if (!payload || payload === '[DONE]') continue
        try {
          const event: SSEEvent = JSON.parse(payload)
          yield event
        } catch {
          // Skip malformed JSON lines
        }
      }
    }
  }
}
