// These fields are for display only. The API checks permissions.
export function readSessionDetails(token: string) {
  try {
    const payload = token.split('.')[1]
    const binary = atob(payload.replace(/-/g, '+').replace(/_/g, '/'))
    const bytes = Uint8Array.from(binary, char => char.charCodeAt(0))
    const { sub, tenant_id, scope } = JSON.parse(new TextDecoder().decode(bytes))

    return {
      userId: typeof sub === 'string' ? sub : 'Unavailable',
      tenantId: typeof tenant_id === 'string' ? tenant_id : 'Unavailable',
      scope: typeof scope === 'string' ? scope : 'Unavailable',
    }
  } catch {
    return null
  }
}
