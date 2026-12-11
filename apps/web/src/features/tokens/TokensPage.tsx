import { useEffect, useState } from 'react'
import { useApi } from '../../auth/useApi'
import { CreateTokenForm } from './CreateTokenForm'
import { NewTokenNotice } from './NewTokenNotice'
import { TokenList, type ApiToken } from './TokenList'

type Props = {
  newToken: string
  setNewToken: (token: string) => void
}

export function TokensPage({ newToken, setNewToken }: Props) {
  const { apiFetch } = useApi()
  const [tokens, setTokens] = useState<ApiToken[] | null>(null)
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
        const response = await apiFetch('/api/tokens', { signal: controller.signal })
        const list: ApiToken[] = await response.json()
        if (!controller.signal.aborted) setTokens(list)
      } catch (err) {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Could not load tokens.')
      }
    }
    void load()
    return () => controller.abort()
  }, [apiFetch, revision])

  return (
    <div className="space-y-6">
      {newToken && <NewTokenNotice key={newToken} token={newToken} onClose={() => setNewToken('')} />}
      <CreateTokenForm onCreated={token => {
        setNewToken(token)
        refresh()
      }} />
      <section className="rounded-lg border border-line bg-white">
        <h2 className="border-b border-line px-5 py-4 text-[15px] font-semibold tracking-tight">Your tokens</h2>
        {error ? <p role="alert" className="flex items-center justify-between gap-4 px-5 py-4 text-sm">{error} <button onClick={refresh} className="h-8 rounded-md px-2.5 text-[13px] font-medium text-muted ring-1 ring-line transition hover:bg-line/50 hover:text-ink focus-visible:ring-4 focus-visible:ring-ink/10 focus-visible:outline-none disabled:opacity-50">Retry</button></p>
          : tokens ? <TokenList tokens={tokens} onRevoked={refresh} /> : <p className="px-5 py-8 text-center text-sm text-muted">Loading tokens…</p>}
      </section>
    </div>
  )
}
