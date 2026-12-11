import { useState, type FormEvent } from 'react'
import { useApi } from '../../auth/useApi'

const scopes = ['stock:read', 'documents:read', 'orders:propose']

export function CreateTokenForm({ onCreated }: { onCreated: (token: string) => void }) {
  const { apiFetch } = useApi()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    const selected = data.getAll('scopes')
    if (!selected.length) {
      setError('Select at least one scope.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const response = await apiFetch('/api/tokens', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: data.get('name'),
          scopes: selected,
          expires_in_days: Number(data.get('days')),
        }),
      })
      const token = (await response.json())?.token
      if (typeof token !== 'string' || !token) throw new Error('Unexpected response from server.')
      onCreated(token)
      form.reset()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create token.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="rounded-lg border border-line bg-white">
      <fieldset disabled={busy} className="min-w-0">
        <legend className="sr-only">Create token</legend>
        <div className="border-b border-line px-5 py-4">
          <h2 className="text-[15px] font-semibold tracking-tight">Create token</h2>
          <p className="mt-0.5 text-[13px] text-muted">For the MCP server in Claude Desktop. Approving orders is never allowed.</p>
        </div>
        <div className="grid gap-5 px-5 py-5 sm:grid-cols-[1fr_9rem]">
          <label className="block text-[13px] font-medium">
            Name <input name="name" required maxLength={100} placeholder="Claude Desktop, laptop" className="mt-1.5 block h-10 w-full rounded-md border border-line bg-white px-3 text-sm text-ink outline-none transition hover:border-muted/50 focus:border-ink focus:ring-4 focus:ring-ink/5 placeholder:text-muted/50" />
          </label>
          <label className="block text-[13px] font-medium">
            Expires in days <input name="days" type="number" min={1} max={90} defaultValue={30} required className="mt-1.5 block h-10 w-full rounded-md border border-line bg-white px-3 text-sm text-ink outline-none transition hover:border-muted/50 focus:border-ink focus:ring-4 focus:ring-ink/5 tabular-nums" />
          </label>
          <fieldset className="sm:col-span-2">
            <legend className="text-[13px] font-medium">Scopes</legend>
            <div className="mt-2 flex flex-wrap gap-2">
              {scopes.map(scope => (
                <label key={scope} className="flex cursor-pointer items-center gap-2 rounded-md border border-line bg-paper px-3 py-2 font-mono text-[12px] transition select-none hover:border-muted/50 has-[:checked]:border-ink has-[:checked]:bg-white has-focus-visible:ring-4 has-focus-visible:ring-ink/10">
                  <input type="checkbox" name="scopes" value={scope} className="size-3.5 accent-ember" /> {scope}
                </label>
              ))}
            </div>
          </fieldset>
        </div>
        <div className="flex items-center justify-between gap-4 border-t border-line bg-paper/60 px-5 py-3">
          {error ? <p role="alert" className="border-l-2 border-ember pl-2.5 text-[13px] text-ink">{error}</p> : <span />}
          <button type="submit" className="h-10 rounded-md bg-ink px-4 text-sm font-medium text-paper transition hover:bg-ink/90 focus-visible:ring-4 focus-visible:ring-ink/15 focus-visible:outline-none active:translate-y-px disabled:cursor-wait disabled:opacity-60 shrink-0">Create token</button>
        </div>
      </fieldset>
    </form>
  )
}
