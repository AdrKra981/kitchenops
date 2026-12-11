import { memo } from 'react'
import type { Message } from './useChatStream'

export const ChatMessage = memo(function ChatMessage({ message }: { message: Message }) {
  return (
    <article className="rounded-lg border border-line bg-white">
      <h2 className="border-b border-line px-5 py-3.5 text-[15px] font-semibold tracking-tight whitespace-pre-wrap">{message.question}</h2>
      <div className="space-y-4 px-5 py-4">
        {message.answer && <p className="max-w-prose text-[15px] leading-relaxed whitespace-pre-wrap">{message.answer}</p>}
        {!message.answer && !message.error && <p className="text-sm text-muted">Searching your documents…</p>}
        {message.error && (
          <p role="status" className="border-l-2 border-ember bg-ember-soft px-3 py-2 text-[13px]">
            {message.answer && <span className="font-medium">Incomplete answer. </span>}{message.error}
          </p>
        )}
        {message.warning && <p className="border-l-2 border-ember/60 pl-3 text-[13px] text-muted">Warning: {message.warning}</p>}
      </div>
      {message.sources.length > 0 && (
        <section className="border-t border-line bg-paper/60 px-5 py-3">
          <h3 className="text-[12px] font-medium text-muted">Sources</h3>
          <ul className="mt-2 flex flex-wrap gap-2">
            {message.sources.map(source => (
              <li key={source.number} className="flex items-center gap-1.5 rounded-md border border-line bg-white px-2 py-1 text-[13px]">
                <span className="font-mono text-[11px] text-muted">[{source.number}]</span> {source.source_url && /^https?:\/\//i.test(source.source_url)
                  ? <a href={source.source_url} className="underline decoration-line underline-offset-2 transition hover:decoration-ink">{source.title}</a> : source.title}
              </li>
            ))}
          </ul>
        </section>
      )}
    </article>
  )
})
