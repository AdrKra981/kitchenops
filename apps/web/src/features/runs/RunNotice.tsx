import { useState } from 'react'
import { useApi } from '../../auth/useApi'
import { sendDecision, type DecisionNotice } from './decision'

type Props = {
  threadId: string
  notice: DecisionNotice
  onChange: (notice: DecisionNotice) => void
  onDismiss: () => void
}

export function RunNotice({ threadId, notice, onChange, onDismiss }: Props) {
  const { apiFetch } = useApi()
  const [busy, setBusy] = useState(false)
  const [feedback, setFeedback] = useState('')

  async function retry() {
    if (busy || notice.kind !== 'saved' || notice.synced) return
    setBusy(true)
    setFeedback('')
    try {
      const synced = await sendDecision(apiFetch, threadId, notice.approved)
      if (synced) onChange({ ...notice, synced })
      else setFeedback('Still waiting for confirmation after your retry.')
    } catch (err) {
      setFeedback(err instanceof Error ? 'Sync attempt failed. ' + err.message : 'Sync attempt failed.')
    } finally {
      setBusy(false)
    }
  }

  const summary = notice.kind === 'unavailable' ? 'This proposal is no longer available.'
    : notice.approved ? 'Approval saved.' : 'Rejection saved.'
  const warning = notice.kind === 'saved' && !notice.synced
  return (
    <div className={`rounded-lg border px-4 py-3 text-[13px] ${warning ? 'border-ember/30 bg-ember-soft' : 'border-line bg-white'}`}>
      <div className="flex items-start justify-between gap-4">
        <div className="space-y-1">
          <p>
            <span className={`mr-2 inline-block size-1.5 -translate-y-px rounded-full ${warning ? 'bg-ember' : notice.kind === 'saved' ? 'bg-emerald-600' : 'bg-muted/50'}`} />
            <span className="text-muted">Proposal from <time dateTime={notice.created_at}>{new Date(notice.created_at).toLocaleString()}</time> ·</span> <span className="font-medium">{summary}</span>
          </p>
          {notice.kind === 'saved' && (notice.synced ? <p className="pl-3.5 text-muted">The assistant confirmed the decision.</p> : (
            <>
              <p className="pl-3.5"><strong className="font-semibold">Warning:</strong> The assistant has not confirmed the decision yet. Report this if it keeps happening.</p>
              {feedback && <p className="pl-3.5 text-muted">{feedback}</p>}
            </>
          ))}
        </div>
        <div className="flex shrink-0 gap-2">
          {warning && <button onClick={retry} disabled={busy} className="h-8 rounded-md px-2.5 text-[13px] font-medium text-muted ring-1 ring-line transition hover:bg-line/50 hover:text-ink focus-visible:ring-4 focus-visible:ring-ink/10 focus-visible:outline-none disabled:opacity-50 bg-white/70">{busy ? 'Retrying sync…' : 'Retry sync'}</button>}
          <button onClick={onDismiss} className={`${warning ? 'bg-white/70 ' : ''}h-8 rounded-md px-2.5 text-[13px] font-medium text-muted ring-1 ring-line transition hover:bg-line/50 hover:text-ink focus-visible:ring-4 focus-visible:ring-ink/10 focus-visible:outline-none disabled:opacity-50`}>Dismiss</button>
        </div>
      </div>
    </div>
  )
}
