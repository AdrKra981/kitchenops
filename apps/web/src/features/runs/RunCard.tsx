import { useState } from 'react'
import { ApiError } from '../../api/ApiError'
import { useApi } from '../../auth/useApi'
import { OrderLines } from './OrderLines'
import { sendDecision, type DecisionNotice } from './decision'
import { money, type Run } from './run'

type Props = {
  run: Run
  onComplete: (notice: DecisionNotice) => void
}

export function RunCard({ run, onComplete }: Props) {
  const { apiFetch } = useApi()
  const [decision, setDecision] = useState<'Approve' | 'Reject' | null>(null)
  const [busy, setBusy] = useState(false)
  const [finishedRun, setFinishedRun] = useState<Run | null>(null)
  const [error, setError] = useState('')
  // A refresh supplies a new run object, so only the submitted snapshot stays locked.
  const submitted = finishedRun === run
  const blocksApproval = run.orders.find(order => !['pending_approval', 'approved'].includes(order.status))
  const blocksRejection = run.orders.find(order => !['pending_approval', 'rejected'].includes(order.status))
  const blocked = decision === 'Approve' ? blocksApproval : blocksRejection
  const totals = new Map<string, number>()
  for (const order of run.orders) {
    totals.set(order.currency, (totals.get(order.currency) ?? 0) + Number(order.total))
  }

  async function confirm() {
    if (!decision || busy || blocked || submitted) return
    setBusy(true)
    setError('')
    try {
      const approved = decision === 'Approve'
      const synced = await sendDecision(apiFetch, run.thread_id, approved)
      setFinishedRun(run)
      onComplete({ kind: 'saved', created_at: run.created_at, approved, synced })
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setFinishedRun(run)
        onComplete({ kind: 'unavailable', created_at: run.created_at })
      } else {
        let message = err instanceof Error ? err.message : 'Could not save the decision.'
        if (err instanceof ApiError && err.status === 422) {
          const body = err.body
          if (body && typeof body === 'object' && 'supplier_ids' in body && Array.isArray(body.supplier_ids)) {
            const ids = new Set(body.supplier_ids)
            const names = run.orders.filter(order => ids.has(order.supplier_id)).map(order => order.supplier_name)
            if (names.length) message += ' ' + names.join(', ')
          }
        }
        setError(message)
      }
    } finally {
      setBusy(false)
      setDecision(null)
    }
  }

  return (
    <article>
      <h2>Proposal from <time dateTime={run.created_at}>{new Date(run.created_at).toLocaleString()}</time></h2>
      <p>{run.orders.length} {run.orders.length === 1 ? 'order' : 'orders'}</p>
      <p>Total: {Array.from(totals, ([currency, value]) => money(value, currency)).join(' + ')}</p>
      {run.has_decided_orders && <p>Some orders in this run already have a decision.</p>}
      {run.orders.map(order => (
        <section key={order.id}>
          <h3>{order.supplier_name}</h3>
          <p>{order.status.replaceAll('_', ' ')} · {money(Number(order.total), order.currency)}</p>
          <OrderLines order={order} />
        </section>
      ))}
      {error && <p role="alert">{error}</p>}
      {blocksApproval && <p>Approval unavailable because the order for {blocksApproval.supplier_name} is {blocksApproval.status}.</p>}
      {blocksRejection && <p>Rejection unavailable because the order for {blocksRejection.supplier_name} is {blocksRejection.status}.</p>}
      {decision ? (
        <>
          <p>{decision} this run?</p>
          <button disabled={busy || submitted || Boolean(blocked)} onClick={confirm}>Confirm {decision === 'Approve' ? 'approval' : 'rejection'}</button>
          <button disabled={busy} onClick={() => setDecision(null)}>Cancel</button>
        </>
      ) : (
        <>
          <button disabled={submitted || Boolean(blocksApproval)} onClick={() => setDecision('Approve')}>Approve</button>
          <button disabled={submitted || Boolean(blocksRejection)} onClick={() => setDecision('Reject')}>Reject</button>
        </>
      )}
    </article>
  )
}
