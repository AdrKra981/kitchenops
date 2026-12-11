import { useState } from 'react'
import { useApi } from '../../auth/useApi'

export type ApiToken = {
  id: string
  name: string
  token_prefix: string
  scopes: string[]
  expires_at: string
  last_used_at: string | null
  revoked_at: string | null
}

function statusOf(token: ApiToken) {
  if (token.revoked_at) return 'revoked'
  return Date.parse(token.expires_at) <= Date.now() ? 'expired' : 'active'
}

const statusDot = {
  active: 'bg-emerald-600',
  expired: 'bg-muted/50',
  revoked: 'bg-ember',
}

export function TokenList({ tokens, onRevoked }: { tokens: ApiToken[], onRevoked: () => void }) {
  const { apiFetch } = useApi()
  const [confirmId, setConfirmId] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function revoke(id: string) {
    setBusy(true)
    setError('')
    try {
      await apiFetch(`/api/tokens/${id}`, { method: 'DELETE' })
      onRevoked()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not revoke token.')
    } finally {
      setBusy(false)
      setConfirmId(null)
    }
  }

  if (!tokens.length) return <p className="px-5 py-8 text-center text-sm text-muted">No tokens yet.</p>
  return (
    <>
      {error && <p role="alert" className="border-b border-line border-l-2 border-l-ember bg-ember-soft px-5 py-2.5 text-[13px]">{error}</p>}
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-line text-[12px] text-muted">
            <tr className="[&>th]:px-4 [&>th:first-child]:pl-5 [&>th:last-child]:pr-5 [&>th]:py-2.5 [&>th]:font-medium [&>th]:whitespace-nowrap"><th>Name</th><th>Prefix</th><th>Scopes</th><th>Status</th><th>Expires</th><th>Last used</th><th><span className="sr-only">Actions</span></th></tr>
          </thead>
          <tbody className="divide-y divide-line">
            {tokens.map(token => {
              const status = statusOf(token)
              return (
                <tr key={token.id} className={`align-middle [&>*]:px-4 [&>*]:py-3 [&>*:first-child]:pl-5 [&>*:last-child]:pr-5 ${status === 'active' ? '' : 'text-muted'}`}>
                  <th scope="row" className="min-w-40 font-medium">{token.name}</th>
                  <td><code className="font-mono text-[12px]">{token.token_prefix}…</code></td>
                  <td>
                    <div className="flex flex-wrap gap-1">
                      {token.scopes.map(scope => <span key={scope} className="rounded border border-line bg-paper px-1.5 py-0.5 font-mono text-[11px]">{scope}</span>)}
                    </div>
                  </td>
                  <td>
                    <span className="inline-flex items-center gap-1.5 text-[13px] whitespace-nowrap">
                      <span className={`size-1.5 rounded-full ${statusDot[status]}`} />{status}
                    </span>
                  </td>
                  <td className="text-[13px] whitespace-nowrap tabular-nums">{new Date(token.expires_at).toLocaleString()}</td>
                  <td className="text-[13px] whitespace-nowrap tabular-nums">{token.last_used_at ? new Date(token.last_used_at).toLocaleString() : 'Never'}</td>
                  <td className="text-right whitespace-nowrap">
                    {status === 'active' && (confirmId === token.id ? (
                      <span className="inline-flex gap-1.5">
                        <button disabled={busy} onClick={() => revoke(token.id)} className="h-8 rounded-md bg-ember px-2.5 text-[13px] font-medium text-white transition hover:bg-ember/90 focus-visible:ring-4 focus-visible:ring-ember/20 focus-visible:outline-none disabled:opacity-50">Confirm</button>
                        <button disabled={busy} onClick={() => setConfirmId(null)} className="h-8 rounded-md px-2.5 text-[13px] font-medium text-muted ring-1 ring-line transition hover:bg-line/50 hover:text-ink focus-visible:ring-4 focus-visible:ring-ink/10 focus-visible:outline-none disabled:opacity-50">Cancel</button>
                      </span>
                    ) : <button disabled={busy} onClick={() => setConfirmId(token.id)} className="h-8 rounded-md px-2.5 text-[13px] font-medium text-muted ring-1 ring-line transition hover:bg-line/50 hover:text-ink focus-visible:ring-4 focus-visible:ring-ink/10 focus-visible:outline-none disabled:opacity-50">Revoke</button>)}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </>
  )
}
