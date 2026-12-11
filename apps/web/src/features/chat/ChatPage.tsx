import { useState, type FormEvent } from 'react'
import { ChatMessage } from './ChatMessage'
import { useChatStream } from './useChatStream'

export function ChatPage() {
  const { messages, streaming, ask, stop } = useChatStream()
  const [question, setQuestion] = useState('')
  const text = question.trim()
  const length = Array.from(text).length
  const valid = length > 0 && length <= 2000

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (streaming || !valid) return
    void ask(text)
    setQuestion('')
  }

  return (
    <div className="space-y-6">
      <p className="text-[13px] text-muted">Each question is answered independently. Earlier questions are shown here for reference.</p>
      {messages.map((message, index) => <ChatMessage key={index} message={message} />)}
      <form onSubmit={submit} className="sticky bottom-4 rounded-lg border border-line bg-white p-3 shadow-[0_8px_24px_-12px_rgb(28_26_23/0.25)]">
        <label className="block">
          <span className="sr-only">Question</span>
          <textarea
            required
            maxLength={2000}
            value={question}
            onChange={event => setQuestion(event.target.value)}
            rows={3}
            placeholder="Ask a question about your documents…"
            className="block w-full resize-y rounded-md border-0 bg-transparent px-2 py-1.5 text-[15px] leading-relaxed text-ink outline-none placeholder:text-muted/60"
          />
        </label>
        <div className="mt-2 flex items-center justify-between gap-4 border-t border-line pt-2.5 pl-2">
          {length > 2000 ? <p className="text-[13px] text-ember">Use 2,000 characters or fewer.</p>
            : <p className="text-[12px] text-muted tabular-nums">{length} / 2000</p>}
          {streaming
            ? <button type="button" onClick={stop} className="h-9 rounded-md px-4 text-sm font-medium text-ink ring-1 ring-line transition hover:bg-line/50 focus-visible:ring-4 focus-visible:ring-ink/10 focus-visible:outline-none">Stop</button>
            : <button type="submit" disabled={!valid} className="h-9 rounded-md bg-ink px-4 text-sm font-medium text-paper transition hover:bg-ink/90 focus-visible:ring-4 focus-visible:ring-ink/15 focus-visible:outline-none active:translate-y-px disabled:cursor-not-allowed disabled:opacity-40">Send</button>}
        </div>
      </form>
    </div>
  )
}
