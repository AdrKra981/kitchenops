import { useState } from 'react'
import { ApiError } from '../../api/ApiError'
import { useApi } from '../../auth/useApi'
import { OrderLines } from './OrderLines'
import { sendDecision, type DecisionNotice } from './decision'
import { money, type Run } from './run'

const orderStatusStyle: Record<string, string> = {
  pending_approval: 'bg-paper text-ink ring-1 ring-line',
  approved: 'bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200',
  rejected: 'bg-ember-soft text-ember ring-1 ring-ember/30',
  sent: 'bg-ink text-paper',
}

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
    <article className="overflow-hidden rounded-lg border border-line bg-white">
      <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2 border-b border-line px-5 py-4">
        <div>
          <h2 className="text-[15px] font-semibold tracking-tight">Proposal from <time dateTime={run.created_at}>{new Date(run.created_at).toLocaleString()}</time></h2>
          <p className="mt-0.5 text-[13px] text-muted">{run.orders.length} {run.orders.length === 1 ? 'order' : 'orders'}</p>
        </div>
        <p className="text-right">
          <span className="block text-[12px] text-muted">Total</span>
          <span className="text-lg font-semibold tracking-tight tabular-nums">{Array.from(totals, ([currency, value]) => money(value, currency)).join(' + ')}</span>
        </p>
      </header>
      {run.has_decided_orders && <p className="border-b border-line bg-ember-soft px-5 py-2.5 text-[13px]">Some orders in this run already have a decision.</p>}
      <div className="divide-y divide-line">
        {run.orders.map(order => (
          <section key={order.id} className="px-5 py-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <h3 className="text-sm font-semibold">{order.supplier_name}</h3>
              <p className="flex items-center gap-3 text-sm">
                <span className={`rounded px-1.5 py-0.5 font-mono text-[11px] ${orderStatusStyle[order.status] ?? orderStatusStyle.pending_approval}`}>{order.status.replaceAll('_', ' ')}</span>
                <span className="sr-only">·</span>
                <span className="font-medium tabular-nums">{money(Number(order.total), order.currency)}</span>
              </p>
            </div>
            <OrderLines order={order} />
          </section>
        ))}
      </div>
      <footer className="flex flex-wrap items-center justify-between gap-4 border-t border-line bg-paper/60 px-5 py-3">
        <div className="space-y-1 text-[13px] text-muted empty:hidden">
          {error && <p role="alert" className="border-l-2 border-ember pl-2.5 text-ink">{error}</p>}
          {blocksApproval && <p>Approval unavailable because the order for {blocksApproval.supplier_name} is {blocksApproval.status}.</p>}
          {blocksRejection && <p>Rejection unavailable because the order for {blocksRejection.supplier_name} is {blocksRejection.status}.</p>}
        </div>
        {decision ? (
          <div className="ml-auto flex items-center gap-2">
            <p className="mr-2 text-sm font-medium">{decision} this run?</p>
            <button disabled={busy} onClick={() => setDecision(null)} className="h-9 rounded-md px-3.5 text-sm font-medium text-ink ring-1 ring-line transition hover:bg-line/50 focus-visible:ring-4 focus-visible:ring-ink/10 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-40">Cancel</button>
            <button disabled={busy || submitted || Boolean(blocked)} onClick={confirm} className={decision === 'Approve' ? 'h-9 rounded-md bg-ink px-4 text-sm font-medium text-paper transition hover:bg-ink/90 focus-visible:ring-4 focus-visible:ring-ink/15 focus-visible:outline-none active:translate-y-px disabled:cursor-not-allowed disabled:opacity-40' : 'h-9 rounded-md bg-ember px-4 text-sm font-medium text-white transition hover:bg-ember/90 focus-visible:ring-4 focus-visible:ring-ember/20 focus-visible:outline-none active:translate-y-px disabled:cursor-not-allowed disabled:opacity-40'}>Confirm {decision === 'Approve' ? 'approval' : 'rejection'}</button>
          </div>
        ) : (
          <div className="ml-auto flex items-center gap-2">
            <button disabled={submitted || Boolean(blocksRejection)} onClick={() => setDecision('Reject')} className="h-9 rounded-md px-3.5 text-sm font-medium text-ink ring-1 ring-line transition hover:bg-line/50 focus-visible:ring-4 focus-visible:ring-ink/10 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-40">Reject</button>
            <button disabled={submitted || Boolean(blocksApproval)} onClick={() => setDecision('Approve')} className="h-9 rounded-md bg-ink px-4 text-sm font-medium text-paper transition hover:bg-ink/90 focus-visible:ring-4 focus-visible:ring-ink/15 focus-visible:outline-none active:translate-y-px disabled:cursor-not-allowed disabled:opacity-40">Approve</button>
          </div>
        )}
      </footer>
    </article>
  )
}
