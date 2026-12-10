import { useState, type FormEvent } from 'react'
import { useApi } from './useApi'

const inputClass =
  'mt-1.5 block h-11 w-full rounded-md border border-line bg-white px-3 text-[15px] text-ink outline-none transition placeholder:text-muted/60 hover:border-muted/50 focus:border-ink focus:ring-4 focus:ring-ink/5'

export function LoginForm() {
  const { login, sessionMessage } = useApi()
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
    <div className="grid min-h-screen lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-ink p-12 text-paper lg:flex">
        <div className="flex items-center gap-2.5">
          <span className="size-2.5 rounded-[3px] bg-ember" />
          <span className="text-sm font-semibold tracking-tight">KitchenOps</span>
        </div>

        <div className="max-w-sm">
          <p className="text-[28px] leading-[1.2] font-medium tracking-tight text-balance">
            Stock, orders and documents, with an assistant that asks before it acts.
          </p>
          <p className="mt-4 text-sm leading-relaxed text-paper/55">
            Every order the agent drafts waits for a manager's approval.
          </p>
        </div>

        <p className="font-mono text-[11px] tracking-wide text-paper/35 uppercase">Restaurant operations panel</p>

        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 opacity-[0.06] [background-image:linear-gradient(var(--color-paper)_1px,transparent_1px),linear-gradient(90deg,var(--color-paper)_1px,transparent_1px)] [background-size:32px_32px] [mask-image:radial-gradient(ellipse_at_bottom_right,black,transparent_70%)]"
        />
      </aside>

      <main className="flex items-center justify-center px-6 py-16">
        <div className="w-full max-w-[360px]">
          <div className="mb-10 flex items-center gap-2.5 lg:hidden">
            <span className="size-2.5 rounded-[3px] bg-ember" />
            <span className="text-sm font-semibold tracking-tight">KitchenOps</span>
          </div>

          <h1 className="text-2xl font-semibold tracking-tight">Sign in</h1>
          <p className="mt-1.5 text-sm text-muted">Use the account your manager created for you.</p>

          <form onSubmit={handleLogin} className="mt-8 space-y-5">
            <div>
              <label className="block text-[13px] font-medium text-ink">
                Email
                <input type="email" name="email" autoComplete="username" required className={inputClass} />
              </label>
            </div>
            <div>
              <label className="block text-[13px] font-medium text-ink">
                Password
                <input
                  type="password"
                  name="password"
                  autoComplete="current-password"
                  required
                  className={inputClass}
                />
              </label>
            </div>
            {(error || sessionMessage) && (
              <p role="alert" className="border-l-2 border-ember bg-ember-soft px-3 py-2.5 text-[13px] text-ink">
                {error || sessionMessage}
              </p>
            )}
            <button
              disabled={loading}
              className="h-11 w-full rounded-md bg-ink text-[15px] font-medium text-paper transition hover:bg-ink/90 focus-visible:ring-4 focus-visible:ring-ink/15 focus-visible:outline-none active:translate-y-px disabled:cursor-wait disabled:opacity-60"
            >
              {loading ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
        </div>
      </main>
    </div>
  )
}
