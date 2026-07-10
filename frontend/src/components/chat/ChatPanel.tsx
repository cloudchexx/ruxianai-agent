import { useEffect, useRef, useState, useCallback } from 'react'
import { clsx } from 'clsx'
import { useChatStore } from '@/store/chatStore'
import type { ToolAction, ConversationMessage } from '@/types/api'

// ─── Props ────────────────────────────────────────────

interface ChatPanelProps {
  studyId: string
}

// ─── Simple markdown renderer (no external dependency) ─

function renderInline(text: string): React.ReactNode[] {
  const parts: React.ReactNode[] = []
  // Handle **bold** markers
  const boldRegex = /\*\*(.+?)\*\*/g
  let lastIndex = 0
  let match: RegExpExecArray | null
  let key = 0

  while ((match = boldRegex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index))
    }
    parts.push(
      <strong key={`b-${key++}`} className="font-semibold">
        {match[1]}
      </strong>,
    )
    lastIndex = boldRegex.lastIndex
  }

  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex))
  }

  return parts.length > 0 ? parts : [text]
}

function MarkdownContent({ content }: { content: string }) {
  const lines = content.split('\n')
  const elements: React.ReactNode[] = []
  const listAccumulator: string[] = []

  const flushList = (key: number) => {
    if (listAccumulator.length > 0) {
      elements.push(
        <ul key={`ul-${key}`} className="mb-1 list-disc pl-4 text-sm text-secondary space-y-0.5">
          {listAccumulator.map((item, i) => (
            <li key={i}>{renderInline(item)}</li>
          ))}
        </ul>,
      )
      listAccumulator.length = 0
    }
  }

  lines.forEach((line, index) => {
    const trimmed = line.trim()

    if (trimmed.startsWith('### ')) {
      flushList(index)
      elements.push(
        <h3
          key={index}
          className="mt-2 mb-1 text-sm font-semibold text-primary"
        >
          {trimmed.slice(4)}
        </h3>,
      )
    } else if (trimmed.startsWith('## ')) {
      flushList(index)
      elements.push(
        <h2
          key={index}
          className="mt-3 mb-1 text-base font-bold text-primary"
        >
          {trimmed.slice(3)}
        </h2>,
      )
    } else if (trimmed.startsWith('# ')) {
      flushList(index)
      elements.push(
        <h1
          key={index}
          className="mt-3 mb-2 text-lg font-bold text-primary"
        >
          {trimmed.slice(2)}
        </h1>,
      )
    } else if (trimmed.startsWith('- ')) {
      listAccumulator.push(trimmed.slice(2))
    } else if (trimmed === '' || trimmed === '---') {
      flushList(index)
      if (trimmed === '---') {
        elements.push(<hr key={index} className="my-2 border-default" />)
      }
    } else {
      flushList(index)
      elements.push(
        <p key={index} className="mb-1 text-sm text-secondary">
          {renderInline(trimmed)}
        </p>,
      )
    }
  })

  flushList(lines.length + 1)

  return <div className="space-y-0.5">{elements}</div>
}

// ─── Tool calls collapse ──────────────────────────────

function ToolCallSection({ actions }: { actions: ToolAction[] }) {
  const [open, setOpen] = useState(false)

  if (!actions || actions.length === 0) return null

  return (
    <div className="mt-2 rounded-md border border-default bg-tertiary text-xs">
      <button
        onClick={() => setOpen(!open)}
        className="flex w-full items-center justify-between px-2.5 py-1.5 text-muted hover:text-primary"
      >
        <span className="font-medium">工具调用 ({actions.length})</span>
        <svg
          className={clsx('h-3 w-3 transition-transform', open && 'rotate-90')}
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={2}
            d="M9 5l7 7-7 7"
          />
        </svg>
      </button>
      {open && (
        <div className="border-t border-default px-2.5 py-2 space-y-1.5">
          {actions.map((action, i) => (
            <div key={i} className="flex items-start gap-2">
              <span
                className={clsx(
                  'mt-0.5 inline-block h-1.5 w-1.5 shrink-0 rounded-full',
                  action.status === 'success'
                    ? 'bg-green-500'
                    : action.status === 'error'
                      ? 'bg-red-500'
                      : 'bg-gray-400',
                )}
              />
              <div className="flex-1 min-w-0">
                <span className="font-medium text-secondary">
                  {action.tool}
                </span>
                <span className="ml-1 text-muted">
                  {action.status === 'success'
                    ? '✓'
                    : action.status === 'error'
                      ? '✗'
                      : '—'}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

// ─── Blinking cursor for streaming messages ─────────

function BlinkingCursor() {
  return (
    <span className="inline-block h-[1em] w-[2px] bg-blue-500 ml-0.5 animate-pulse" />
  )
}

// ─── Message bubble ───────────────────────────────────

function MessageBubble({
  message,
  isStreaming = false,
}: {
  message: ConversationMessage
  isStreaming?: boolean
}) {
  const isUser = message.role === 'user'
  const isSystem = message.role === 'system'
  const hasGuardrail =
    message.guardrail_hits && message.guardrail_hits.length > 0
  const actions = (message.actions_taken as { tools?: ToolAction[] } | undefined)
    ?.tools

  return (
    <div
      className={clsx(
        'flex animate-message-in',
        isUser ? 'justify-end' : 'justify-start',
      )}
    >
      <div
        className={clsx(
          'max-w-[85%] rounded-lg px-3 py-2',
          isUser && 'bg-blue-500 text-white',
          !isUser && !isSystem && 'bg-tertiary text-primary',
          isSystem && 'bg-tertiary text-muted italic text-xs text-center',
        )}
      >
        {/* Guardrail banner */}
        {hasGuardrail && (
          <div className="mb-2 rounded border border-danger bg-danger px-2 py-1 text-xs text-danger">
            ⚠ {message.guardrail_hits!.join('; ')}
          </div>
        )}

        {/* Content */}
        {isUser ? (
          <p className="text-sm whitespace-pre-wrap">{message.content}</p>
        ) : isSystem ? (
          <p className="text-xs italic">{message.content}</p>
        ) : (
          <span className="inline">
            <MarkdownContent content={message.content} />
            {isStreaming && <BlinkingCursor />}
          </span>
        )}

        {/* Tool calls */}
        {actions && actions.length > 0 && <ToolCallSection actions={actions} />}
      </div>
    </div>
  )
}

// ─── Chat panel ───────────────────────────────────────

export default function ChatPanel({ studyId }: ChatPanelProps) {
  const {
    sessions,
    activeSessionId,
    messages,
    loading,
    sending,
    streaming,
    streamingMessageId,
    streamingStatus,
    error,
    loadHistory,
    sendMessage,
    sendMessageStream,
    selectSession,
    deleteSession,
    newSession,
  } = useChatStore()

  const [input, setInput] = useState('')
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  // Load history on mount
  useEffect(() => {
    loadHistory(studyId)
  }, [studyId, loadHistory])

  // Auto-scroll to bottom when messages change
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // Auto-resize textarea
  useEffect(() => {
    const ta = textareaRef.current
    if (ta) {
      ta.style.height = 'auto'
      ta.style.height = `${Math.min(ta.scrollHeight, 120)}px`
    }
  }, [input])

  // Error auto-dismiss
  useEffect(() => {
    if (error) {
      const timer = setTimeout(() => {
        useChatStore.setState({ error: null })
      }, 5000)
      return () => clearTimeout(timer)
    }
  }, [error])

  const handleSend = useCallback(async () => {
    const text = input.trim()
    if (!text || sending || streaming) return
    setInput('')
    try {
      await sendMessageStream(studyId, text)
    } catch {
      // Error state is managed inside the store; nothing extra needed here
    }
  }, [input, sending, streaming, studyId, sendMessageStream])

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault()
        handleSend()
      }
    },
    [handleSend],
  )

  const handleDeleteSession = useCallback(
    (sessionId: string) => {
      deleteSession(studyId, sessionId)
    },
    [studyId, deleteSession],
  )

  // ── Render ──

  return (
    <div className="flex h-full flex-col">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-default pb-3">
        <h3 className="text-sm font-semibold text-primary">AI 阅片助手</h3>
        <button
          onClick={newSession}
          className="rounded-md bg-accent px-2.5 py-1 text-xs font-medium text-accent transition-colors hover:bg-[var(--accent-border)]"
        >
          + 新建对话
        </button>
      </div>

      {/* Session selector */}
      {sessions.length > 0 && (
        <div className="mt-2">
          <div className="relative">
            <select
              value={activeSessionId ?? ''}
              onChange={(e) => {
                if (e.target.value) {
                  selectSession(e.target.value)
                }
              }}
              className="w-full appearance-none rounded-md border border-default bg-secondary px-2.5 py-1.5 pr-7 text-xs text-primary focus:border-blue-400 focus:outline-none"
            >
              {activeSessionId === null && (
                <option value="">新对话</option>
              )}
              {sessions.map((s, i) => (
                <option key={s.session_id} value={s.session_id}>
                  对话 {i + 1}
                  {s.created_at
                    ? ` - ${new Date(s.created_at).toLocaleDateString('zh-CN')}`
                    : ''}
                </option>
              ))}
            </select>
            <svg
              className="pointer-events-none absolute right-2 top-1/2 h-3 w-3 -translate-y-1/2 text-muted"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M19 9l-7 7-7-7"
              />
            </svg>
          </div>
          {activeSessionId && (
            <button
              onClick={() => handleDeleteSession(activeSessionId)}
              className="mt-1 text-xs text-muted transition-colors hover:text-danger"
            >
              删除此对话
            </button>
          )}
        </div>
      )}

      {/* Error banner */}
      {error && (
        <div className="mt-2 rounded-md border border-danger bg-danger px-3 py-2 text-xs text-danger">
          {error}
        </div>
      )}

      {/* Messages area */}
      <div className="mt-3 flex-1 overflow-y-auto space-y-3">
        {loading ? (
          <div className="flex items-center justify-center py-12">
            <div className="h-5 w-5 animate-spin rounded-full border-2 border-blue-200 border-t-blue-500" />
            <span className="ml-2 text-xs text-muted">加载对话历史...</span>
          </div>
        ) : messages.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-12 text-center">
            <svg
              className="mb-3 h-10 w-10 text-muted"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={1.5}
                d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z"
              />
            </svg>
            <p className="text-sm text-muted">
              向AI助手提问，获取诊断解读和建议
            </p>
          </div>
        ) : (
          <>
            {messages.map((msg) => (
              <MessageBubble
                key={msg.id}
                message={msg}
                isStreaming={streaming && msg.id === streamingMessageId}
              />
            ))}
            {(sending || streaming) && (
              <div className="flex justify-start">
                <div className="max-w-[85%] rounded-lg bg-tertiary px-3 py-2">
                  <div className="flex items-center gap-2">
                    <div className="h-3 w-3 animate-spin rounded-full border-2 border-blue-300 border-t-blue-600" />
                    <span className="text-xs text-muted">AI思考中...</span>
                  </div>
                  {streamingStatus && (
                    <p className="mt-1 text-[10px] text-muted/70">
                      {streamingStatus}
                    </p>
                  )}
                </div>
              </div>
            )}
          </>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Input area */}
      <div className="mt-3 shrink-0">
        <div className="flex items-end gap-2 rounded-lg border border-default bg-secondary p-2">
          <textarea
            ref={textareaRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="输入您的问题..."
            disabled={sending || streaming}
            rows={1}
            className={clsx(
              'flex-1 resize-none border-0 bg-transparent text-sm text-primary placeholder:text-muted focus:outline-none',
              (sending || streaming) && 'opacity-50',
            )}
          />
          <button
            onClick={handleSend}
            disabled={!input.trim() || sending || streaming}
            className={clsx(
              'flex shrink-0 items-center gap-1 rounded-md px-3 py-1.5 text-xs font-medium transition-colors',
              input.trim() && !sending && !streaming
                ? 'bg-blue-600 text-white hover:bg-blue-700'
                : 'bg-tertiary text-muted cursor-not-allowed',
            )}>
            {sending || streaming ? (
              <div className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent" />
            ) : (
              <svg
                className="h-3.5 w-3.5"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M12 19V5m0 0l-7 7m7-7l7 7"
                />
              </svg>
            )}
            <span>发送</span>
          </button>
        </div>
        <p className="mt-1 text-xs text-muted">Enter 发送 · Shift+Enter 换行</p>
      </div>
    </div>
  )
}
