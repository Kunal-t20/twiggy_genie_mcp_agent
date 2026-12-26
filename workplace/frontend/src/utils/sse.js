import { isRecord } from './format'
export class StreamInterrupted extends Error {
  constructor() {
    super('The stream ended without a completion event.')
    this.name = 'StreamInterrupted'
  }
}
export async function* readSse(body) {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let event = 'message'
  let id
  let data = []
  let dataLength = 0
  let ended = false
  try {
    while (!ended) {
      const chunk = await reader.read()
      ended = chunk.done
      buffer += ended ? decoder.decode() : decoder.decode(chunk.value, { stream: true })
      let cursor = 0
      while (cursor < buffer.length) {
        const tail = buffer.slice(cursor)
        const eol = tail.search(/[\r\n]/)
        if (eol === -1 || (!ended && tail[eol] === '\r' && eol === tail.length - 1)) break
        const line = tail.slice(0, eol)
        cursor += eol + (tail.slice(eol, eol + 2) === '\r\n' ? 2 : 1)
        if (line === '') {
          if (data.length) yield { event, id, data: data.join('\n') }
          event = 'message'
          id = undefined
          data = []
          dataLength = 0
          continue
        }
        const colon = line.indexOf(':')
        const field = colon < 0 ? line : line.slice(0, colon)
        const value = colon < 0 ? '' : line.slice(colon + 1).replace(/^ /, '')
        if (field === 'event') event = value || 'message'
        if (field === 'id' && !value.includes('\0')) id = value
        if (field === 'data') {
          data.push(value)
          dataLength += value.length + 1
          if (dataLength > 1_000_000) throw new StreamInterrupted()
        }
      }
      buffer = buffer.slice(cursor)
      if (buffer.length > 1_000_000) throw new StreamInterrupted()
    }
  } finally {
    if (!ended) await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}
const hasText = (data, ...keys) => keys.every((key) => typeof data[key] === 'string')
const hasNumber = (data, ...keys) => keys.every((key) => typeof data[key] === 'number')
const listOf = (value, valid) => Array.isArray(value) && value.every(valid)
const textList = (value) => listOf(value, (entry) => typeof entry === 'string')
const eta = (value) => isRecord(value) && hasNumber(value, 'minutes')
const lineItems = (value) =>
  listOf(
    value,
    (item) =>
      isRecord(item) &&
      hasText(item, 'dish_id', 'name') &&
      hasNumber(item, 'quantity', 'unit_price', 'line_total'),
  )
const restaurant = (value) => isRecord(value) && hasText(value, 'name', 'id', 'city', 'cuisine')
const budget = (value) =>
  isRecord(value) &&
  hasNumber(value, 'effective_budget', 'over_by') &&
  typeof value.exceeds_budget === 'boolean'
const delivery = (value) => isRecord(value) && hasText(value, 'address', 'city')
const cart = (value) =>
  isRecord(value) &&
  hasNumber(value, 'version', 'total') &&
  lineItems(value.items) &&
  budget(value.budget) &&
  (value.restaurant === null || restaurant(value.restaurant)) &&
  listOf(value.issues, (issue) => isRecord(issue) && hasText(issue, 'code', 'message', 'dish_id'))
const order = (value) =>
  isRecord(value) &&
  hasText(value, 'id', 'status', 'restaurant_name') &&
  hasNumber(value, 'total') &&
  eta(value.eta) &&
  delivery(value.delivery) &&
  lineItems(value.items)
const dish = (value) =>
  isRecord(value) &&
  hasText(value, 'id', 'name', 'veg_type', 'restaurant_id') &&
  hasNumber(value, 'price', 'spice_level') &&
  textList(value.allergens) &&
  eta(value.eta)
export function recommendationItems(value) {
  return listOf(value, dish) ? value : null
}
export function isCheckoutPreview(value) {
  return (
    isRecord(value) &&
    hasText(value, 'approval_id', 'expires_at') &&
    !Number.isNaN(Date.parse(String(value.expires_at))) &&
    (value.stage === 'initial' || value.stage === 'additional') &&
    hasNumber(value, 'total', 'cart_version') &&
    lineItems(value.items) &&
    restaurant(value.restaurant) &&
    eta(value.eta) &&
    delivery(value.delivery) &&
    budget(value.budget) &&
    textList(value.warnings) &&
    typeof value.additional_confirmation_required === 'boolean'
  )
}
export function decodeChatEvent(frame) {
  let data
  try {
    data = JSON.parse(frame.data)
  } catch {
    return null
  }
  if (!isRecord(data)) return null
  const { event } = frame
  let valid
  switch (event) {
    case 'message_start':
      valid = hasText(data, 'conversation_id', 'turn_id')
      break
    case 'text_delta':
      valid = hasText(data, 'text')
      break
    case 'tool_start':
      valid = hasText(data, 'tool', 'call_id') && isRecord(data.arguments)
      break
    case 'tool_end':
      valid = hasText(data, 'tool', 'call_id', 'status')
      break
    case 'recommendations':
      valid = listOf(data.items, dish)
      break
    case 'cart_updated':
      valid = cart(data.cart)
      break
    case 'order_preview':
    case 'approval_required':
      valid = isCheckoutPreview(data)
      break
    case 'approval_invalidated':
      valid = hasText(data, 'reason')
      break
    case 'order_placed':
    case 'order_status':
      valid = order(data.order)
      break
    case 'guardrail':
    case 'error':
      valid = hasText(data, 'code', 'message')
      break
    case 'message_end':
      valid = data.status === 'completed' || data.status === 'error'
      break
    default:
      return null
  }
  return valid ? { event, data } : null
}
export async function readChatEvents(response, handle) {
  if (!response.body || !response.headers.get('content-type')?.includes('text/event-stream')) {
    throw new StreamInterrupted()
  }
  let completed = false
  const seen = new Set()
  for await (const frame of readSse(response.body)) {
    if (completed || (frame.id && seen.has(frame.id))) continue
    const event = decodeChatEvent(frame)
    if (!event) continue
    if (frame.id) seen.add(frame.id)
    handle(event)
    if (event.event === 'message_end') completed = true
  }
  if (!completed) throw new StreamInterrupted()
}
