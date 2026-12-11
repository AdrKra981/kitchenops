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
    <>
      {newToken && <NewTokenNotice key={newToken} token={newToken} onClose={() => setNewToken('')} />}
      <CreateTokenForm onCreated={token => {
        setNewToken(token)
        refresh()
      }} />
      <h2>Your tokens</h2>
      {error ? <p role="alert">{error} <button onClick={refresh}>Retry</button></p>
        : tokens ? <TokenList tokens={tokens} onRevoked={refresh} /> : <p>Loading tokens…</p>}
    </>
  )
}
