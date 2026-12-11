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
  return (
    <div>
      <p>Proposal from <time dateTime={notice.created_at}>{new Date(notice.created_at).toLocaleString()}</time> · {summary}</p>
      {notice.kind === 'saved' && (notice.synced ? <p>The assistant confirmed the decision.</p> : (
        <>
          <p><strong>Warning:</strong> The assistant has not confirmed the decision yet. Report this if it keeps happening.</p>
          <button onClick={retry} disabled={busy}>{busy ? 'Retrying sync…' : 'Retry sync'}</button>
          {feedback && <p>{feedback}</p>}
        </>
      ))}
      <button onClick={onDismiss}>Dismiss</button>
    </div>
  )
}
