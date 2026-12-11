export type Source = {
  number: number
  title: string
  source_url: string | null
  scope: string
}

type ChatEvent =
  | { event: 'token', data: { text: string } }
  | { event: 'done', data: { answer: string, sources: Source[], warning: string | null } }
  | { event: 'error', data: { message: string } }

function isSource(source: Partial<Source> | null): boolean {
  if (typeof source?.number !== 'number') return false
  if (typeof source.title !== 'string' || typeof source.scope !== 'string') return false
  return source.source_url === null || typeof source.source_url === 'string'
}

const invalidEvent: ChatEvent = {
  event: 'error',
  data: { message: 'The server sent an invalid chat event.' },
}

function readEvent(event: string, json: string): ChatEvent {
  let data
  try {
    data = JSON.parse(json)
  } catch {
    return invalidEvent
  }
  if (!data) return invalidEvent

  if (event === 'token') {
    if (typeof data.text !== 'string') return invalidEvent
    return { event, data: { text: data.text } }
  }
  if (event === 'error') {
    if (typeof data.message !== 'string' || !data.message.trim()) return invalidEvent
    return { event, data: { message: data.message } }
  }

  const { answer, sources, warning } = data
  if (typeof answer !== 'string') return invalidEvent
  if (!Array.isArray(sources) || !sources.every(isSource)) return invalidEvent
  if (warning !== null && typeof warning !== 'string') return invalidEvent
  return { event: 'done', data: { answer, sources, warning } }
}

export function parseEvents(buffer: string) {
  const blocks = buffer.split(/\r?\n\r?\n/)
  const rest = blocks.pop() ?? ''
  const events: ChatEvent[] = []
  for (const block of blocks) {
    let event = ''
    const dataLines: string[] = []
    for (const line of block.split(/\r?\n/)) {
      if (line.startsWith('event:')) event = line.slice(6).trim()
      if (line.startsWith('data:')) dataLines.push(line.replace(/^data: ?/, ''))
    }

    if (event !== 'token' && event !== 'done' && event !== 'error') continue

    const item = readEvent(event, dataLines.join('\n'))
    events.push(item)
    if (item.event !== 'token') break
  }
  return { events, rest }
}
