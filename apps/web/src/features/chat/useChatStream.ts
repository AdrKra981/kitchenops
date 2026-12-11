import { useEffect, useRef, useState } from 'react'
import { useApi } from '../../auth/useApi'
import { parseEvents, type Source } from './sse'

const connectionLost = 'Connection lost before the answer was complete.'

export type Message = {
  question: string
  answer: string
  sources: Source[]
  warning: string | null
  error?: string
}

export function useChatStream() {
  const { apiFetch } = useApi()
  const [messages, setMessages] = useState<Message[]>([])
  const [streaming, setStreaming] = useState(false)
  const active = useRef<AbortController | null>(null)

  function stop() {
    active.current?.abort()
  }

  useEffect(() => () => active.current?.abort(), [])

  async function ask(question: string) {
    if (active.current) return
    const controller = new AbortController()
    let timer: number | undefined

    function resetIdleTimeout(milliseconds: number) {
      window.clearTimeout(timer)
      timer = window.setTimeout(() => {
        controller.abort(new DOMException('Timed out waiting for the server to send data.', 'TimeoutError'))
      }, milliseconds)
    }

    active.current = controller
    setStreaming(true)
    setMessages(prev => [...prev, { question, answer: '', sources: [], warning: null }])

    function update(change: (message: Message) => Message) {
      setMessages(prev => [...prev.slice(0, -1), change(prev[prev.length - 1])])
    }

    try {
      resetIdleTimeout(60_000)
      const response = await apiFetch('/ai/chat/stream', {
        method: 'POST',
        headers: { Accept: 'text/event-stream', 'Content-Type': 'application/json' },
        body: JSON.stringify({ question }),
        signal: controller.signal,
      })
      if (!response.body || !response.headers.get('Content-Type')?.startsWith('text/event-stream')) {
        throw new Error('The server did not return an answer stream.')
      }
      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      while (true) {
        const { value, done } = await reader.read().catch(() => {
          throw new Error(connectionLost)
        })
        if (done) throw new Error(connectionLost)
        resetIdleTimeout(30_000)
        const { events, rest } = parseEvents(buffer + decoder.decode(value, { stream: true }))
        buffer = rest
        for (const item of events) {
          if (item.event === 'error') throw new Error(item.data.message)
          if (item.event === 'done') {
            update(message => ({ ...message, ...item.data }))
            return
          }
          update(message => ({ ...message, answer: message.answer + item.data.text }))
        }
      }
    } catch (err) {
      let error = err instanceof Error ? err.message : 'Could not complete the answer.'
      if (controller.signal.aborted) {
        const reason = controller.signal.reason
        error = reason instanceof DOMException && reason.name === 'TimeoutError' ? reason.message : 'Stopped.'
      }
      update(message => ({ ...message, error }))
    } finally {
      window.clearTimeout(timer)
      controller.abort()
      active.current = null
      setStreaming(false)
    }
  }

  return { messages, streaming, ask, stop }
}
