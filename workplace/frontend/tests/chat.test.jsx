import { beforeEach, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Link, MemoryRouter, Route, Routes } from 'react-router-dom'
import { GeniePage } from '../src/pages/GeniePage'
import { AssistantText } from '../src/components/chat/ChatContent'
import { CartPanel } from '../src/components/cart/CartPanel'
import { useAuthStore } from '../src/stores/auth.store'
import { resetChat } from '../src/stores/chat.store'
import { useUiStore } from '../src/stores/ui.store'
import { cart, emptyCart, order, preview, profile, sse, streamResponse } from './fixtures'

const conversation = { id: 'chat-1', created_at: '2026-12-24T00:00:00Z', updated_at: '2026-12-24T00:00:00Z' }
const end = sse('message_end', { status: 'completed' })
const encoder = new TextEncoder()

beforeEach(() => {
  useAuthStore.getState().signIn('test-session')
  resetChat()
  useUiStore.setState({ drawer: null, cartBusy: false })
})

function renderChat(fetch) {
  vi.stubGlobal('fetch', fetch)
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: 30000, gcTime: 0 },
      mutations: { retry: false },
    },
  })
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/genie/chat-1']}>
        <Link to="/genie/chat-2">Other conversation</Link>
        <Link to="/genie/chat-1">Original conversation</Link>
        <Routes>
          <Route
            path="/genie/:conversationId"
            element={
              <>
                <GeniePage />
                <CartPanel />
              </>
            }
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

it('renders real frame shapes during a turn and synchronizes the cart before stream completion', async () => {
  let stream
  let persisted = []
  let currentCart = emptyCart
  const fetch = vi.fn(async (url) => {
    if (url.endsWith('/users/me')) return Response.json(profile)
    if (url.endsWith('/cart')) return Response.json(currentCart)
    if (url.endsWith('/messages'))
      return new Response(
        new ReadableStream({
          start(controller) {
            stream = controller
          },
        }),
        { headers: { 'content-type': 'text/event-stream' } },
      )
    return Response.json({ ...conversation, messages: persisted, pending_checkout: null })
  })
  renderChat(fetch)
  await screen.findByRole('heading', { name: 'What are you craving?' })
  await userEvent.type(screen.getByRole('textbox', { name: 'Message Genie' }), 'Add D0001')
  await userEvent.click(screen.getByRole('button', { name: 'Send message' }))
  await waitFor(() => expect(stream).toBeTruthy())
  const start = sse('tool_start', {
    tool: 'add_to_cart',
    call_id: '1',
    arguments: {
      dish_id: 'D0001',
      quantity: 1,
      confirmation_id: 'private-reference',
    },
  })
  await act(async () => stream.enqueue(encoder.encode(start)))
  expect(await screen.findByText('add_to_cart')).toBeVisible()
  expect(screen.getByText('Running')).toBeVisible()
  fireEvent.click(screen.getByText('add_to_cart'))
  expect(screen.queryByText('private-reference')).not.toBeInTheDocument()
  currentCart = cart
  await act(async () => {
    stream.enqueue(
      encoder.encode(sse('tool_end', { tool: 'add_to_cart', call_id: '1', status: 'ok', count: 1 })),
    )
    stream.enqueue(encoder.encode(sse('cart_updated', { cart })))
    stream.enqueue(encoder.encode(sse('text_delta', { text: 'Cart updated.' })))
  })
  expect(await screen.findByText('Cart updated.')).toBeVisible()
  expect(screen.getByText('Mysore Masala Dosa')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Stop streaming' })).toBeVisible()
  persisted = [
    { id: 1, role: 'user', content: 'Add D0001', details: {} },
    { id: 2, role: 'assistant', content: 'Cart updated.', details: {} },
  ]
  await act(async () => {
    stream.enqueue(encoder.encode(end))
    stream.close()
  })
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Stop streaming' })).toBeNull())
  expect(screen.getAllByText('Cart updated.')).toHaveLength(1)
})

it('requires one intentional click per approval stage and submits the fresh reference exactly once', async () => {
  let pending = preview
  let made = 0
  let messages = []
  const actions = []
  const fetch = vi.fn(async (url, options) => {
    if (url.endsWith('/users/me')) return Response.json(profile)
    if (url.endsWith('/cart')) return Response.json(made ? emptyCart : cart)
    if (url.includes('/api/orders?'))
      return Response.json({ items: made ? [order] : [], limit: 12, offset: 0, has_more: false })
    if (url.endsWith('/approve')) {
      const action = JSON.parse(options.body)
      actions.push(action)
      if (actions.length === 1) {
        pending = { ...preview, approval_id: 'second-stage', stage: 'additional' }
        messages = [{ id: 2, role: 'assistant', content: 'Confirm again.', details: {} }]
        return streamResponse(
          sse('approval_required', pending),
          sse('text_delta', { text: 'Confirm again.' }),
          end,
        )
      }
      made++
      pending = null
      messages = [...messages, { id: 3, role: 'assistant', content: 'Order placed.', details: {} }]
      return streamResponse(sse('order_placed', { order }), sse('text_delta', { text: 'Order placed.' }), end)
    }
    return Response.json({ ...conversation, messages, pending_checkout: pending })
  })
  renderChat(fetch)
  const first = await screen.findByRole('button', { name: 'Continue to second approval' })
  expect(actions).toHaveLength(0)
  act(() => {
    first.click()
    first.click()
  })
  const second = await screen.findByRole('button', { name: 'Confirm over-budget or high-value order' })
  await waitFor(() => expect(second).toBeEnabled())
  expect(actions).toEqual([{ approval_id: 'first-stage', decision: 'approve' }])
  expect(made).toBe(0)
  act(() => {
    second.click()
    second.click()
  })
  await screen.findByText('Order placed.')
  await waitFor(() => expect(actions).toHaveLength(2))
  expect(actions[1]).toEqual({ approval_id: 'second-stage', decision: 'approve' })
  expect(made).toBe(1)
})

it('blocks further mutations on incomplete streams until a read-only turn reconciles state', async () => {
  const posted = []
  const fetch = vi.fn(async (url, options) => {
    if (url.endsWith('/users/me')) return Response.json(profile)
    if (url.endsWith('/cart')) return Response.json(emptyCart)
    if (url.includes('/api/orders?'))
      return Response.json({ items: [], limit: 12, offset: 0, has_more: false })
    if (url.endsWith('/messages')) {
      posted.push(JSON.parse(options.body).message)
      if (posted.length === 1) return streamResponse(sse('text_delta', { text: 'Partial response' }))
      return streamResponse(sse('cart_updated', { cart: emptyCart }), end)
    }
    return Response.json({ ...conversation, messages: [], pending_checkout: null })
  })
  renderChat(fetch)
  await screen.findByRole('heading', { name: 'What are you craving?' })
  await userEvent.type(screen.getByRole('textbox', { name: 'Message Genie' }), 'Add D0001')
  await userEvent.click(screen.getByRole('button', { name: 'Send message' }))
  const refresh = await screen.findByRole('button', { name: 'Check latest state' })
  expect(screen.getByText(/The turn was interrupted/)).toBeVisible()
  expect(screen.getByRole('button', { name: 'Send message' })).toBeDisabled()
  await userEvent.click(refresh)
  expect(await screen.findByText('Cart and order history refreshed.')).toBeVisible()
  expect(posted).toEqual(['Add D0001', 'Show my cart.'])
})

it('submits rapid repeats once and keeps a streaming turn in its own conversation', async () => {
  let writer
  let posted = 0
  let saved = []
  const fetch = vi.fn(async (url) => {
    if (url.endsWith('/users/me')) return Response.json(profile)
    if (url.endsWith('/cart')) return Response.json(emptyCart)
    if (url.endsWith('/messages')) {
      posted++
      return new Response(
        new ReadableStream({
          start(controller) {
            writer = controller
          },
        }),
        {
          headers: { 'content-type': 'text/event-stream' },
        },
      )
    }
    if (url.includes('chat-2'))
      return Response.json({
        ...conversation,
        id: 'chat-2',
        messages: [{ id: 2, role: 'assistant', content: 'Other conversation history.', details: {} }],
        pending_checkout: null,
      })
    return Response.json({ ...conversation, messages: saved, pending_checkout: null })
  })
  renderChat(fetch)
  await screen.findByRole('heading', { name: 'What are you craving?' })
  const textbox = screen.getByRole('textbox', { name: 'Message Genie' })
  await userEvent.type(textbox, 'Find vegetarian dinner')
  act(() => {
    textbox.form.requestSubmit()
    textbox.form.requestSubmit()
  })
  await waitFor(() => expect(writer).toBeTruthy())
  expect(posted).toBe(1)
  await act(async () => {
    writer.enqueue(
      encoder.encode(
        sse('message_start', { conversation_id: 'chat-1', turn_id: 'test-turn', user_message_id: 10 }),
      ),
    )
    writer.enqueue(encoder.encode(sse('text_delta', { text: 'Partial answer.' })))
  })
  expect(await screen.findByText('Partial answer.')).toBeVisible()
  await userEvent.click(screen.getByRole('link', { name: 'Other conversation' }))
  expect(await screen.findByText('Other conversation history.')).toBeVisible()
  expect(screen.queryByText('Partial answer.')).not.toBeInTheDocument()
  saved = [
    { id: 10, role: 'user', content: 'Find vegetarian dinner', details: {} },
    { id: 11, role: 'assistant', content: 'Partial answer.', details: {} },
  ]
  await act(async () => {
    writer.enqueue(encoder.encode(sse('message_end', { status: 'completed', assistant_message_id: 11 })))
    writer.close()
  })
  await userEvent.click(screen.getByRole('link', { name: 'Original conversation' }))
  expect(await screen.findByText('Partial answer.')).toBeVisible()
  expect(screen.getAllByText('Partial answer.')).toHaveLength(1)
  expect(posted).toBe(1)
})

it('renders the final assistant explanation once when an error event carries it too', async () => {
  const message = 'That dish lists an excluded allergen.'
  let saved = []
  const fetch = vi.fn(async (url) => {
    if (url.endsWith('/users/me')) return Response.json(profile)
    if (url.endsWith('/cart')) return Response.json(emptyCart)
    if (url.endsWith('/messages')) {
      saved = [{ id: 1, role: 'assistant', content: message, details: {} }]
      return streamResponse(
        sse('error', { code: 'ALLERGEN_VIOLATION', message }),
        sse('text_delta', { text: message }),
        sse('message_end', { status: 'error', assistant_message_id: 1 }),
      )
    }
    return Response.json({ ...conversation, messages: saved, pending_checkout: null })
  })
  renderChat(fetch)
  await screen.findByRole('heading', { name: 'What are you craving?' })
  await userEvent.type(screen.getByRole('textbox', { name: 'Message Genie' }), 'Add one D0010.')
  await userEvent.click(screen.getByRole('button', { name: 'Send message' }))
  await waitFor(() => expect(screen.getAllByText(message)).toHaveLength(1))
})


it('links to an earlier Genie chat without making arbitrary assistant links clickable', () => {
  const path = '/genie/12345678-1234-1234-1234-123456789abc'
  render(
    <MemoryRouter>
      <AssistantText text={`Review [earlier chat](${path}) or [external site](https://example.org).`} />
    </MemoryRouter>,
  )
  expect(screen.getByRole('link', {name: 'earlier chat'})).toHaveAttribute('href', path)
  expect(screen.queryByRole('link', {name: 'external site'})).not.toBeInTheDocument()
})
