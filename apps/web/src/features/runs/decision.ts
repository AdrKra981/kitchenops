type ApiFetch = (path: string, options: RequestInit) => Promise<Response>

export type DecisionNotice =
  | { kind: 'unavailable', created_at: string }
  | { kind: 'saved', created_at: string, approved: boolean, synced: boolean }

export async function sendDecision(apiFetch: ApiFetch, threadId: string, approved: boolean): Promise<boolean> {
  const response = await apiFetch(`/api/agent-runs/${encodeURIComponent(threadId)}/decision`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ approved }),
  })
  const result = await response.json()
  return result.agent_synced === true
}
