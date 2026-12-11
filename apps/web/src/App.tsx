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
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-8 px-6">
          <div className="flex items-center gap-2.5">
            <span className="size-2.5 rounded-[3px] bg-ember" />
            <span className="text-sm font-semibold tracking-tight">KitchenOps</span>
          </div>
          <nav aria-label="Main navigation" className="flex h-full items-stretch gap-1">
            {(['Overview', 'Tokens'] as const).map(item => (
              <button
                key={item}
                aria-current={page === item ? 'page' : undefined}
                onClick={() => setPage(item)}
                className="relative px-2.5 text-[13px] font-medium text-muted transition hover:text-ink focus-visible:outline-none focus-visible:after:bg-ink/30 after:absolute after:inset-x-2.5 after:-bottom-px after:h-0.5 after:rounded-full aria-[current=page]:text-ink aria-[current=page]:after:bg-ember"
              >
                {item}
              </button>
            ))}
          </nav>
          <button
            onClick={logout}
            className="ml-auto rounded-md px-2.5 py-1.5 text-[13px] font-medium text-muted transition hover:bg-line/60 hover:text-ink focus-visible:ring-4 focus-visible:ring-ink/10 focus-visible:outline-none"
          >
            Sign out
          </button>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-6 py-10">
        <h1 className="mb-6 text-2xl font-semibold tracking-tight">{page}</h1>
        {page === 'Overview' ? <SessionSummary /> : <TokensPage newToken={newToken} setNewToken={setNewToken} />}
      </main>
    </div>
  )
}

export default App
