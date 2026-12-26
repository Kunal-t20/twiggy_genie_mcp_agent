import { json } from './api'
const endpoint = '/api/cart'
const item = (id) => endpoint + '/items/' + encodeURIComponent(id)
export const cartApi = {
  get: (signal) => json(endpoint, { signal }),
  add: (dish_id) => json(endpoint + '/items', { method: 'POST', body: { dish_id, quantity: 1 } }),
  update: (id, quantity) => json(item(id), { method: 'PATCH', body: { quantity } }),
  remove: (id) => json(item(id), { method: 'DELETE' }),
  clear: () => json(endpoint, { method: 'DELETE' }),
}
