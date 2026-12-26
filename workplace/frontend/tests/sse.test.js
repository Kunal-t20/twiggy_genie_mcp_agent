import { describe, expect, it, vi } from 'vitest'
import { readChatEvents, readSse, StreamInterrupted } from '../src/utils/sse'
import { sse, streamResponse } from './fixtures'

describe('authenticated POST stream decoder', () => {
  it('joins line data and decodes UTF-8 and CRLF across byte boundaries', async () => {
    const bytes = new TextEncoder().encode(
      ':heartbeat\r\nevent: text_delta\r\ndata: {\r\ndata: "text":"₹300"}\r\n\r\n' +
        sse('message_end', { status: 'completed' }),
    )
    const body = new ReadableStream({
      start(controller) {
        for (const byte of bytes) controller.enqueue(Uint8Array.of(byte))
        controller.close()
      },
    })
    const events = vi.fn()
    await readChatEvents(new Response(body, { headers: { 'content-type': 'text/event-stream' } }), events)
    expect(events.mock.calls.map(([event]) => event)).toEqual([
      { event: 'text_delta', data: { text: '₹300' } },
      { event: 'message_end', data: { status: 'completed' } },
    ])
  })

  it('skips invalid payloads and unknown events while preserving valid tool frames', async () => {
    const events = vi.fn()
    await readChatEvents(
      streamResponse(
        sse('text_delta', { text: 10 }),
        'event: cart_updated\ndata: {invalid}\n\n',
        sse('unknown_event', { text: 'ignore' }),
        sse('tool_start', { call_id: '1', tool: 'view_cart', arguments: {} }),
        sse('message_end', { status: 'completed' }),
      ),
      events,
    )
    expect(events.mock.calls.map(([event]) => event.event)).toEqual(['tool_start', 'message_end'])
  })

  it('rejects premature EOF and non-SSE responses', async () => {
    await expect(
      readChatEvents(streamResponse(sse('text_delta', { text: 'Partial' })), vi.fn()),
    ).rejects.toBeInstanceOf(StreamInterrupted)
    await expect(readChatEvents(Response.json({}), vi.fn())).rejects.toBeInstanceOf(StreamInterrupted)
  })

  it('releases a still-open stream when the consumer cancels reading', async () => {
    const cancel = vi.fn()
    const body = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(sse('text_delta', { text: 'Partial' })))
      },
      cancel,
    })
    for await (const frame of readSse(body)) {
      expect(frame.event).toBe('text_delta')
      break
    }
    expect(cancel).toHaveBeenCalledOnce()
    expect(body.locked).toBe(false)
  })
})

it('applies repeated text from distinct delta IDs and finalizes only once', async () => {
  const events = vi.fn()
  const a = 'id: turn:1\n' + sse('text_delta', { text: 'ha' })
  await readChatEvents(
    streamResponse(
      a,
      a,
      'id: turn:2\n' + sse('text_delta', { text: 'ha' }),
      'id: turn:3\n' + sse('message_end', { status: 'completed' }),
      'id: turn:4\n' + sse('message_end', { status: 'completed' }),
      'id: turn:5\n' + sse('text_delta', { text: 'late' }),
    ),
    events,
  )
  expect(events.mock.calls.map(([event]) => event.event)).toEqual(['text_delta', 'text_delta', 'message_end'])
  expect(events.mock.calls.map(([event]) => event.data.text ?? '').join('')).toBe('haha')
})
