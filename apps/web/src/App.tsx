import { useState, type FormEvent } from 'react'
import { useApi } from './useApi'

function App() {
  const { login, logout, loggedIn, sessionMessage, sessionDetails } = useApi()
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setError('')
    setLoading(true)
    try {
      await login(String(fields.get('email')), String(fields.get('password')))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sign-in failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main>
      <h1>KitchenOps</h1>
      {loggedIn ? (
        <section>
          <h2>Signed in as</h2>
          {sessionDetails ? (
            <dl>
              <dt>User ID</dt>
              <dd>{sessionDetails.userId}</dd>
              <dt>Tenant ID</dt>
              <dd>{sessionDetails.tenantId}</dd>
              <dt>Scope</dt>
              <dd>{sessionDetails.scope}</dd>
            </dl>
          ) : (
            <p>Session details are unavailable.</p>
          )}
          <button onClick={logout}>Sign out</button>
        </section>
      ) : (
        <form onSubmit={handleLogin}>
          <div>
            <label>
              Email <input type="email" name="email" autoComplete="username" required />
            </label>
          </div>
          <div>
            <label>
              Password <input type="password" name="password" autoComplete="current-password" required />
            </label>
          </div>
          {(error || sessionMessage) && <p role="alert">{error || sessionMessage}</p>}
          <button disabled={loading}>{loading ? 'Signing in…' : 'Sign in'}</button>
        </form>
      )}
    </main>
  )
}

export default App
