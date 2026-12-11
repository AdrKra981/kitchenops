import { useState } from 'react'

export function NewTokenNotice({ token, onClose }: { token: string, onClose: () => void }) {
  const [message, setMessage] = useState('')

  async function copy() {
    try {
      await navigator.clipboard.writeText(token)
      setMessage('Copied.')
    } catch {
      setMessage('Select the token and copy it manually.')
    }
  }

  return (
    <section>
      <h2>Token created</h2>
      <p>Copy this token now. You can only see it once.</p>
      <code>{token}</code>
      <button onClick={copy}>Copy</button>
      <button onClick={onClose}>Close</button>
      <p role="status">{message}</p>
    </section>
  )
}
