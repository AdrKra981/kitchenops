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
    <>
      <div role="status">
        {Object.entries(notices).map(([id, notice]) => (
          <RunNotice key={id} threadId={id} notice={notice}
            onChange={next => onNotice(id, next, notice)} onDismiss={() => onNotice(id, null)} />
        ))}
      </div>
      {error && <p role="alert">{error} <button onClick={refresh}>Retry</button></p>}
      {!error && runs === null && <p>Loading runs…</p>}
      {runs?.length === 0 && <p>Nothing waiting for approval.</p>}
      {runs?.map(run => (
        <RunCard key={run.thread_id} run={run} onComplete={notice => {
          onNotice(run.thread_id, notice)
          refresh()
        }} />
      ))}
    </>
  )
}
