import { create } from 'zustand'
import type {
  ConversationMessage,
  ConversationSession,
  ChatResponse,
} from '@/types/api'
import * as chatApi from '@/api/chat'
import type { SSEDoneEvent } from '@/api/chat'

interface ChatState {
  /** All loaded conversation sessions for the current study */
  sessions: ConversationSession[]
  /** Currently active session ID (null means new unsaved conversation) */
  activeSessionId: string | null
  /** Messages displayed in the chat area */
  messages: ConversationMessage[]
  /** Loading history */
  loading: boolean
  /** Sending a message (non-streaming) */
  sending: boolean
  /** True while a streaming response is being received */
  streaming: boolean
  /** ID of the assistant message currently being streamed */
  streamingMessageId: string | null
  /** Current streaming status message (tool name, step description) */
  streamingStatus: string | null
  /** Error message to display */
  error: string | null

  // Actions
  loadHistory: (studyId: string) => Promise<void>
  sendMessage: (
    studyId: string,
    message: string,
  ) => Promise<ChatResponse | null>
  sendMessageStream: (
    studyId: string,
    message: string,
  ) => Promise<void>
  selectSession: (sessionId: string) => void
  deleteSession: (studyId: string, sessionId: string) => Promise<void>
  newSession: () => void
  reset: () => void
}

const initialState = {
  sessions: [],
  activeSessionId: null,
  messages: [],
  loading: false,
  sending: false,
  streaming: false,
  streamingMessageId: null,
  streamingStatus: null,
  error: null,
}

export const useChatStore = create<ChatState>((set, get) => ({
  ...initialState,

  loadHistory: async (studyId: string) => {
    set({ loading: true, error: null })
    try {
      const sessions = await chatApi.getConversations(studyId)
      if (sessions.length > 0) {
        const first = sessions[0]
        set({
          sessions,
          activeSessionId: first.session_id,
          messages: first.messages,
          loading: false,
        })
      } else {
        set({ sessions, messages: [], loading: false })
      }
    } catch (err) {
      set({
        loading: false,
        error: err instanceof Error ? err.message : '加载对话历史失败',
      })
    }
  },

  sendMessage: async (studyId: string, message: string) => {
    const tempId = `temp-${Date.now()}`
    const userMsg: ConversationMessage = {
      id: tempId,
      role: 'user',
      content: message,
    }

    set((state) => ({
      messages: [...state.messages, userMsg],
      sending: true,
      error: null,
    }))

    try {
      const response = await chatApi.sendMessage(studyId, {
        message,
        session_id: get().activeSessionId ?? undefined,
      })

      const agentMsg: ConversationMessage = {
        id: `agent-${Date.now()}`,
        role: 'agent',
        content: response.reply,
        actions_taken:
          response.actions.length > 0
            ? { tools: response.actions }
            : undefined,
        guardrail_hits: response.guardrail_hit
          ? ['AI回答受安全护栏拦截']
          : undefined,
      }

      set((state) => {
        const newMessages = [...state.messages, agentMsg]
        const sessionExists = state.sessions.some(
          (s) => s.session_id === response.session_id,
        )

        return {
          messages: newMessages,
          activeSessionId: response.session_id,
          sending: false,
          sessions: sessionExists
            ? state.sessions.map((s) =>
                s.session_id === response.session_id
                  ? { ...s, messages: newMessages }
                  : s,
              )
            : [
                ...state.sessions,
                {
                  session_id: response.session_id,
                  study_id: studyId,
                  messages: newMessages,
                },
              ],
        }
      })

      return response
    } catch (err) {
      set({
        sending: false,
        error: err instanceof Error ? err.message : '发送消息失败',
      })
      return null
    }
  },

  sendMessageStream: async (studyId: string, message: string) => {
    const userTempId = `temp-${Date.now()}`
    const agentTempId = `agent-${Date.now()}-stream`

    const userMsg: ConversationMessage = {
      id: userTempId,
      role: 'user',
      content: message,
    }

    const agentMsg: ConversationMessage = {
      id: agentTempId,
      role: 'agent',
      content: '',
    }

    // Add user message + empty assistant placeholder
    set((state) => ({
      messages: [...state.messages, userMsg, agentMsg],
      streaming: true,
      streamingMessageId: agentTempId,
      error: null,
    }))

    try {
      const stream = chatApi.sendMessageStream(studyId, {
        message,
        session_id: get().activeSessionId ?? undefined,
      })

      // Accumulate tool calls and final done event info
      const toolCalls: Array<{ tool: string; args: Record<string, unknown>; status: string }> = []
      let doneEvent: SSEDoneEvent | null = null

      for await (const event of stream) {
        switch (event.type) {
          case 'text': {
            // Append text content to the streaming assistant message
            set((state) => ({
              messages: state.messages.map((msg) =>
                msg.id === agentTempId
                  ? { ...msg, content: msg.content + event.content }
                  : msg,
              ),
            }))
            break
          }
          case 'tool_call': {
            // Show tool call in the actions_taken of the assistant message
            toolCalls.push({
              tool: event.name,
              args: event.args,
              status: 'running',
            })
            set((state) => ({
              messages: state.messages.map((msg) =>
                msg.id === agentTempId
                  ? {
                      ...msg,
                      actions_taken: {
                        tools: [...toolCalls],
                      } as Record<string, unknown>,
                    }
                  : msg,
              ),
            }))
            break
          }
          case 'status': {
            set({ streamingStatus: event.message })
            break
          }
          case 'done': {
            doneEvent = event
            break
          }
        }
      }

      // Finalize the assistant message
      if (doneEvent) {
        const finalActions = doneEvent.actions.map((a) => ({
          tool: a.tool,
          args: a.args,
          status: a.status,
        }))

        set((state) => {
          const updatedMessages = state.messages.map((msg) =>
            msg.id === agentTempId
              ? {
                  ...msg,
                  actions_taken:
                    finalActions.length > 0
                      ? ({ tools: finalActions } as Record<string, unknown>)
                      : undefined,
                  guardrail_hits: doneEvent!.guardrail_hit
                    ? ['AI回答受安全护栏拦截']
                    : undefined,
                }
              : msg,
          )

          // If we have an active session ID, update the session in the sessions list
          const currentSessionId = state.activeSessionId ?? `session-${Date.now()}`
          const sessionExists = state.sessions.some(
            (s) => s.session_id === currentSessionId,
          )

          return {
            messages: updatedMessages,
            activeSessionId: currentSessionId,
            streaming: false,
            streamingMessageId: null,
            streamingStatus: null,
            sessions: sessionExists
              ? state.sessions.map((s) =>
                  s.session_id === currentSessionId
                    ? { ...s, messages: updatedMessages }
                    : s,
                )
              : [
                  ...state.sessions,
                  {
                    session_id: currentSessionId,
                    study_id: studyId,
                    messages: updatedMessages,
                  },
                ],
          }
        })
      } else {
        // Stream ended without a done event — still clear streaming state
        set({ streaming: false, streamingMessageId: null, streamingStatus: null })
      }
    } catch (err) {
      // Update the placeholder message with error info
      const errorText = err instanceof Error ? err.message : '发送消息失败'
      set((state) => ({
        streaming: false,
        streamingMessageId: null,
        streamingStatus: null,
        error: errorText,
        messages: state.messages.map((msg) =>
          msg.id === agentTempId
            ? { ...msg, content: `**错误**: ${errorText}` }
            : msg,
        ),
      }))
    }
  },

  selectSession: (sessionId: string) => {
    const session = get().sessions.find((s) => s.session_id === sessionId)
    if (session) {
      set({
        activeSessionId: sessionId,
        messages: session.messages,
        error: null,
      })
    }
  },

  deleteSession: async (studyId: string, sessionId: string) => {
    set({ error: null })
    try {
      await chatApi.deleteConversation(studyId, sessionId)
      set((state) => {
        const sessions = state.sessions.filter(
          (s) => s.session_id !== sessionId,
        )
        const nextSession = sessions.length > 0 ? sessions[0] : null
        return {
          sessions,
          activeSessionId: nextSession ? nextSession.session_id : null,
          messages: nextSession ? nextSession.messages : [],
        }
      })
    } catch (err) {
      set({
        error: err instanceof Error ? err.message : '删除会话失败',
      })
    }
  },

  newSession: () => {
    set({ activeSessionId: null, messages: [], error: null })
  },

  reset: () => {
    set({ ...initialState })
  },
}))
