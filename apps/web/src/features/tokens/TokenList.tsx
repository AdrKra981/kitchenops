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

  if (!tokens.length) return <p>No tokens yet.</p>
  return (
    <>
      {error && <p role="alert">{error}</p>}
      <table>
        <thead>
          <tr><th>Name</th><th>Prefix</th><th>Scopes</th><th>Status</th><th>Expires</th><th>Last used</th><th>Actions</th></tr>
        </thead>
        <tbody>
          {tokens.map(token => {
            const status = statusOf(token)
            return (
              <tr key={token.id}>
                <th scope="row">{token.name}</th>
                <td><code>{token.token_prefix}</code></td>
                <td>{token.scopes.join(', ')}</td>
                <td>{status}</td>
                <td>{new Date(token.expires_at).toLocaleString()}</td>
                <td>{token.last_used_at ? new Date(token.last_used_at).toLocaleString() : 'Never'}</td>
                <td>
                  {status === 'active' && (confirmId === token.id ? (
                    <>
                      <button disabled={busy} onClick={() => revoke(token.id)}>Confirm</button>
                      <button disabled={busy} onClick={() => setConfirmId(null)}>Cancel</button>
                    </>
                  ) : <button disabled={busy} onClick={() => setConfirmId(token.id)}>Revoke</button>)}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </>
  )
}
