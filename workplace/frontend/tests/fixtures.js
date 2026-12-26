export const restaurant = {
  id: 'R001',
  name: 'Chaat Hub 1',
  city: 'Bengaluru',
  cuisine: 'South Indian',
  is_open: true,
  open_hours: '10:00-23:00',
  price_band: 2,
  rating: 4.7,
}
export const item = {
  dish_id: 'D0001',
  name: 'Mysore Masala Dosa',
  quantity: 1,
  unit_price: 343,
  line_total: 343,
}
export const budget = {
  default_budget: 300,
  requested_budget: null,
  effective_budget: 300,
  exceeds_budget: true,
  over_by: 43,
}
export const eta = { minutes: 36, uses_city_center: true, estimated: true }
export const cart = { version: 1, items: [item], subtotal: 343, total: 343, budget, issues: [], restaurant }
export const emptyCart = { ...cart, version: 2, total: 0, subtotal: 0, items: [], restaurant: null }
export const profile = {
  id: 'profile',
  name: 'Mira Rao',
  email: 'mira@example.com',
  delivery_address: '24 Evaluation Lane',
  default_budget: 300,
  city: 'Bengaluru',
  diet: 'veg',
  allergens: [],
  latitude: null,
  longitude: null,
}
export const preview = {
  approval_id: 'first-stage',
  stage: 'initial',
  expires_at: '2099-02-01T00:00:00Z',
  cart_version: 1,
  items: [item],
  subtotal: 343,
  total: 343,
  budget,
  restaurant,
  eta,
  warnings: ['BUDGET_EXCEEDED'],
  additional_confirmation_required: true,
  delivery: {
    address: '24 Evaluation Lane',
    city: 'Bengaluru',
    latitude: 12.9,
    longitude: 77.5,
    uses_city_center: true,
  },
}
export const order = {
  id: 'order-1',
  restaurant_id: restaurant.id,
  restaurant_name: restaurant.name,
  items: [item],
  subtotal: 343,
  total: 343,
  eta,
  delivery: preview.delivery,
  status: 'PLACED',
  status_history: [{ status: 'PLACED', at: '2026-12-24T00:00:00Z' }],
  created_at: '2026-12-24T00:00:00Z',
  updated_at: '2026-12-24T00:00:00Z',
  cancelled_at: null,
  cancellation_reason: null,
}

export function sse(event, data, newline = '\n') {
  return 'event: ' + event + newline + 'data: ' + JSON.stringify(data) + newline + newline
}

export function streamResponse(...frames) {
  const encoder = new TextEncoder()
  return new Response(
    new ReadableStream({
      start(controller) {
        for (const frame of frames) controller.enqueue(encoder.encode(frame))
        controller.close()
      },
    }),
    { headers: { 'content-type': 'text/event-stream' } },
  )
}
