import { useState } from 'react'
import { LoginForm } from './auth/LoginForm'
import { SessionSummary } from './auth/SessionSummary'
import { useApi } from './auth/useApi'
import { TokensPage } from './features/tokens/TokensPage'

function App() {
  const { loggedIn } = useApi()
  return loggedIn ? <Dashboard /> : <LoginForm />
}

function Dashboard() {
  const { logout } = useApi()
  const [page, setPage] = useState<'Overview' | 'Tokens'>('Overview')
  const [newToken, setNewToken] = useState('')

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-10 border-b border-line bg-paper/85 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-5xl items-center justify-between px-6">
          <div className="flex items-center gap-2.5">
            <span className="size-2.5 rounded-[3px] bg-ember" />
            <span className="text-sm font-semibold tracking-tight">KitchenOps</span>
          </div>
          <button
            onClick={logout}
            className="rounded-md px-2.5 py-1.5 text-[13px] font-medium text-muted transition hover:bg-line/60 hover:text-ink focus-visible:ring-4 focus-visible:ring-ink/10 focus-visible:outline-none"
          >
            Sign out
          </button>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-6 py-10">
        <nav aria-label="Main navigation">
          <button aria-pressed={page === 'Overview'} onClick={() => setPage('Overview')}>Overview</button>
          <button aria-pressed={page === 'Tokens'} onClick={() => setPage('Tokens')}>Tokens</button>
        </nav>
        <h1 className="mb-6 text-2xl font-semibold tracking-tight">{page}</h1>
        {page === 'Overview' ? <SessionSummary /> : <TokensPage newToken={newToken} setNewToken={setNewToken} />}
      </main>
    </div>
  )
}

export default App
