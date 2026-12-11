import { useState } from 'react'
import { Navigate, NavLink, Outlet, Route, Routes } from 'react-router'
import { LoginForm } from './auth/LoginForm'
import { SessionSummary } from './auth/SessionSummary'
import { useApi } from './auth/useApi'
import { TokensPage } from './features/tokens/TokensPage'
import { RunsPage } from './features/runs/RunsPage'
import { ChatPage } from './features/chat/ChatPage'
import type { DecisionNotice } from './features/runs/decision'

function App() {
  const { loggedIn } = useApi()
  return loggedIn ? <DashboardRoutes /> : <LoginForm />
}

function DashboardRoutes() {
  const [newToken, setNewToken] = useState('')
  const [runNotices, setRunNotices] = useState<Record<string, DecisionNotice>>({})
  const pages = [
    { path: '/', title: 'Overview', element: <SessionSummary /> },
    { path: '/tokens', title: 'Tokens', element: <TokensPage newToken={newToken} setNewToken={setNewToken} /> },
    { path: '/runs', title: 'Runs', element: <RunsPage notices={runNotices} onNotice={(id, notice, previous) => {
      setRunNotices(current => {
        if (previous && current[id] !== previous) return current
        if (notice) return { ...current, [id]: notice }
        const remaining = { ...current }
        delete remaining[id]
        return remaining
      })
    }} /> },
    { path: '/chat', title: 'Chat', element: <ChatPage /> },
  ]

  return (
    <Routes>
      <Route element={<Dashboard pages={pages} />}>
        {pages.map(({ path, title, element }) => (
          <Route key={path} path={path} element={<>
            <h1 className="mb-6 text-2xl font-semibold tracking-tight">{title}</h1>
            {element}
          </>} />
        ))}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}

function Dashboard({ pages }: { pages: { path: string, title: string }[] }) {
  const { logout } = useApi()
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-10 border-b border-line bg-paper/85 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-8 px-6">
          <div className="flex items-center gap-2.5">
            <span className="size-2.5 rounded-[3px] bg-ember" />
            <span className="text-sm font-semibold tracking-tight">KitchenOps</span>
          </div>
          <nav aria-label="Main navigation" className="flex h-full items-stretch gap-1">
            {pages.map(({ path, title }) => (
              <NavLink
                key={path}
                to={path}
                end
                className="relative flex items-center px-2.5 text-[13px] font-medium text-muted transition hover:text-ink focus-visible:outline-none focus-visible:after:bg-ink/30 after:absolute after:inset-x-2.5 after:-bottom-px after:h-0.5 after:rounded-full aria-[current=page]:text-ink aria-[current=page]:after:bg-ember"
              >
                {title}
              </NavLink>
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
        <Outlet />
      </main>
    </div>
  )
}

export default App
