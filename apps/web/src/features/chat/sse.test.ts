import { describe, expect, it } from 'vitest'
import { parseEvents } from './sse'

const block = (event: string, data: unknown) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`
const source = { number: 1, title: 'Supplier terms', source_url: null, scope: 'tenant' }
const invalid = { event: 'error', data: { message: 'The server sent an invalid chat event.' } }

describe('parseEvents', () => {
  it('parses one complete event and leaves nothing behind', () => {
    expect(parseEvents(block('token', { text: 'Salmon ' }))).toEqual({
      events: [{ event: 'token', data: { text: 'Salmon ' } }],
      rest: '',
    })
  })

  it('returns several events from one chunk in order', () => {
    const { events } = parseEvents(block('token', { text: 'a' }) + block('token', { text: 'b' }))
    expect(events.map(e => e.event === 'token' && e.data.text)).toEqual(['a', 'b'])
  })

  it('keeps an event cut between chunks until the rest arrives', () => {
    const whole = block('token', { text: 'Salmon fillet' })
    const first = parseEvents(whole.slice(0, 20))
    expect(first.events).toEqual([])

    const second = parseEvents(first.rest + whole.slice(20))
    expect(second.events).toEqual([{ event: 'token', data: { text: 'Salmon fillet' } }])
    expect(second.rest).toBe('')
  })

  it('handles a separator split across chunks', () => {
    const whole = block('token', { text: 'x' })
    const first = parseEvents(whole.slice(0, -1))
    expect(first.events).toEqual([])
    expect(parseEvents(first.rest + '\n').events).toHaveLength(1)
  })

  it('returns an incomplete trailing event as rest', () => {
    const { events, rest } = parseEvents(block('token', { text: 'a' }) + 'event: token\ndata: {"te')
    expect(events).toHaveLength(1)
    expect(rest).toBe('event: token\ndata: {"te')
  })

  it('accepts CRLF line endings and data without a space', () => {
    const { events } = parseEvents('event: token\r\ndata:{"text":"crlf"}\r\n\r\n')
    expect(events).toEqual([{ event: 'token', data: { text: 'crlf' } }])
  })

  it('joins multi-line data with a newline', () => {
    const { events } = parseEvents('event: token\ndata: {"text":\ndata: "joined"}\n\n')
    expect(events).toEqual([{ event: 'token', data: { text: 'joined' } }])
  })

  it('keeps Polish text and escaped newlines from the JSON payload', () => {
    const { events } = parseEvents(block('token', { text: 'Łosoś\npieczony' }))
    expect(events).toEqual([{ event: 'token', data: { text: 'Łosoś\npieczony' } }])
  })

  it('decodes a character split between byte chunks only with stream: true', () => {
    const bytes = new TextEncoder().encode(block('token', { text: 'Łosoś' }))
    const cut = bytes.indexOf(0xc5) + 1 // inside the two-byte "Ł"
    const read = (stream: boolean) => {
      const decoder = new TextDecoder()
      return decoder.decode(bytes.slice(0, cut), { stream }) + decoder.decode(bytes.slice(cut), { stream })
    }

    expect(parseEvents(read(true)).events).toEqual([{ event: 'token', data: { text: 'Łosoś' } }])
    expect(read(false)).toContain('�')
  })

  it('skips comments and unknown events', () => {
    const { events } = parseEvents(': keep-alive\n\n' + block('ping', {}) + 'data: {"text":"no event"}\n\n' + block('token', { text: 'kept' }))
    expect(events).toEqual([{ event: 'token', data: { text: 'kept' } }])
  })

  it('accepts done with valid sources and a null warning', () => {
    const { events } = parseEvents(block('done', { answer: 'See [1].', sources: [source], warning: null }))
    expect(events).toEqual([{ event: 'done', data: { answer: 'See [1].', sources: [source], warning: null } }])
  })

  it('turns done with one malformed source into an invalid-event error', () => {
    const { events } = parseEvents(block('done', { answer: 'x', sources: [source, { ...source, title: null }], warning: null }))
    expect(events).toEqual([invalid])
  })

  it.each([
    ['malformed JSON', 'event: token\ndata: {"text": \n\n'],
    ['missing data', 'event: token\n\n'],
    ['null data', 'event: token\ndata: null\n\n'],
    ['token without text', block('token', { value: 'x' })],
    ['blank error message', block('error', { message: '  ' })],
    ['done without answer', block('done', { sources: [], warning: null })],
    ['done with a numeric warning', block('done', { answer: 'x', sources: [], warning: 1 })],
  ])('reports %s as an invalid-event error', (_label, input) => {
    expect(parseEvents(input).events).toEqual([invalid])
  })

  it('passes the server error message through', () => {
    const { events } = parseEvents(block('error', { message: 'Chat could not complete the answer.' }))
    expect(events).toEqual([{ event: 'error', data: { message: 'Chat could not complete the answer.' } }])
  })

  it('stops at the first done or error and ignores anything after it', () => {
    const input = block('token', { text: 'a' }) + block('error', { message: 'Stopped.' }) + block('token', { text: 'late' })
    expect(parseEvents(input).events.map(e => e.event)).toEqual(['token', 'error'])
  })
})
