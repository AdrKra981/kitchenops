import { useState } from 'react'

export function NewTokenNotice({ token, onClose }: { token: string, onClose: () => void }) {
  const [message, setMessage] = useState('')

  async function copy() {
    try {
      await navigator.clipboard.writeText(token)
      setMessage('Copied.')
    } catch {
      setMessage('Select the token and copy it manually.')
    }
  }

  return (
    <section className="rounded-lg border border-ember/30 bg-ember-soft px-5 py-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-[15px] font-semibold tracking-tight">Token created</h2>
          <p className="mt-0.5 text-[13px] text-ink/70">Copy this token now. You can only see it once.</p>
        </div>
        <button onClick={onClose} className="h-8 rounded-md px-2.5 text-[13px] font-medium text-muted ring-1 ring-line transition hover:bg-line/50 hover:text-ink focus-visible:ring-4 focus-visible:ring-ink/10 focus-visible:outline-none disabled:opacity-50 bg-white/60">Close</button>
      </div>
      <div className="mt-3 flex items-stretch gap-2">
        <code className="min-w-0 flex-1 rounded-md border border-ember/20 bg-white px-3 py-2.5 font-mono text-[13px] break-all select-all">{token}</code>
        <button onClick={copy} className="h-10 rounded-md bg-ink px-4 text-sm font-medium text-paper transition hover:bg-ink/90 focus-visible:ring-4 focus-visible:ring-ink/15 focus-visible:outline-none active:translate-y-px disabled:cursor-wait disabled:opacity-60 h-auto">Copy</button>
      </div>
      <p role="status" className="mt-2 min-h-5 text-[13px] text-ink/70">{message}</p>
    </section>
  )
}
