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
    <form onSubmit={submit}>
      <fieldset disabled={busy}>
        <legend>Create token</legend>
        <label>Name <input name="name" required maxLength={100} /></label>
        <fieldset>
          <legend>Scopes</legend>
          {scopes.map(scope => (
            <label key={scope}><input type="checkbox" name="scopes" value={scope} /> {scope}</label>
          ))}
        </fieldset>
        <label>Expires in days <input name="days" type="number" min={1} max={90} defaultValue={30} required /></label>
        <button type="submit">Create token</button>
      </fieldset>
      {error && <p role="alert">{error}</p>}
    </form>
  )
}
