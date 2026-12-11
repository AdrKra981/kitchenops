import { useApi } from './useApi'

export function SessionSummary() {
  const { sessionDetails } = useApi()

  return (
    <section className="rounded-lg border border-line bg-white">
      <header className="border-b border-line px-5 py-4">
        <h2 className="text-[15px] font-semibold tracking-tight">Signed in as</h2>
        <p className="mt-0.5 text-[13px] text-muted">Decoded from your access token, for display only.</p>
      </header>
      {sessionDetails ? (
        <dl className="divide-y divide-line text-sm">
          <div className="grid gap-1 px-5 py-3.5 sm:grid-cols-[9rem_1fr] sm:gap-4">
            <dt className="text-muted">User ID</dt>
            <dd className="font-mono text-[13px] break-all">{sessionDetails.userId}</dd>
          </div>
          <div className="grid gap-1 px-5 py-3.5 sm:grid-cols-[9rem_1fr] sm:gap-4">
            <dt className="text-muted">Tenant ID</dt>
            <dd className="font-mono text-[13px] break-all">{sessionDetails.tenantId}</dd>
          </div>
          <div className="grid gap-1 px-5 py-3.5 sm:grid-cols-[9rem_1fr] sm:gap-4">
            <dt className="text-muted">Scope</dt>
            <dd className="flex flex-wrap gap-1.5">
              {sessionDetails.scope.split(' ').map(scope => (
                <span
                  key={scope}
                  className="rounded border border-line bg-paper px-1.5 py-0.5 font-mono text-[12px] text-ink"
                >
                  {scope}
                </span>
              ))}
            </dd>
          </div>
        </dl>
      ) : (
        <p className="px-5 py-4 text-sm text-muted">Session details are unavailable.</p>
      )}
    </section>
  )
}
