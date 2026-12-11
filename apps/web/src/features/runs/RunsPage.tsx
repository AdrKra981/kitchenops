import { useEffect, useState } from 'react'
import { useApi } from '../../auth/useApi'
import { RunCard } from './RunCard'
import { RunNotice } from './RunNotice'
import type { DecisionNotice } from './decision'
import type { Run } from './run'

type Props = {
  notices: Record<string, DecisionNotice>
  onNotice: (threadId: string, notice: DecisionNotice | null, previous?: DecisionNotice) => void
}

export function RunsPage({ notices, onNotice }: Props) {
  const { apiFetch } = useApi()
  const [runs, setRuns] = useState<Run[] | null>(null)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)

  function refresh() {
    setError('')
    setRevision(value => value + 1)
  }

  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      try {
        const response = await apiFetch('/api/agent-runs/pending', { signal: controller.signal })
        const list: Run[] = await response.json()
        if (!controller.signal.aborted) setRuns(list)
      } catch (err) {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Could not load runs.')
      }
    }
    void load()
    return () => controller.abort()
  }, [apiFetch, revision])

  return (
    <div className="space-y-6">
      <div role="status" className="space-y-3 empty:hidden">
        {Object.entries(notices).map(([id, notice]) => (
          <RunNotice key={id} threadId={id} notice={notice}
            onChange={next => onNotice(id, next, notice)} onDismiss={() => onNotice(id, null)} />
        ))}
      </div>
      {error && <p role="alert" className="flex items-center justify-between gap-4 rounded-lg border border-line border-l-2 border-l-ember bg-white px-5 py-4 text-sm">{error} <button onClick={refresh} className="h-8 rounded-md px-2.5 text-[13px] font-medium text-muted ring-1 ring-line transition hover:bg-line/50 hover:text-ink focus-visible:ring-4 focus-visible:ring-ink/10 focus-visible:outline-none disabled:opacity-50">Retry</button></p>}
      {!error && runs === null && <p className="rounded-lg border border-line bg-white px-5 py-10 text-center text-sm text-muted">Loading runs…</p>}
      {runs?.length === 0 && (
        <p className="rounded-lg border border-dashed border-line px-5 py-12 text-center text-sm text-muted">Nothing waiting for approval.</p>
      )}
      {runs?.map(run => (
        <RunCard key={run.thread_id} run={run} onComplete={notice => {
          onNotice(run.thread_id, notice)
          refresh()
        }} />
      ))}
    </div>
  )
}
