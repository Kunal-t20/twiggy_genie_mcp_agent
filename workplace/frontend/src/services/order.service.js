import { json, params } from './api'
const endpoint = '/api/orders'
const order = (id) => endpoint + '/' + encodeURIComponent(id)
export const orderApi = {
  list: (offset = 0, signal) => json(endpoint + params({ offset, limit: 12 }), { signal }),
  get: (id, signal) => json(order(id), { signal }),
  cancel: (id) => json(order(id) + '/cancel', { method: 'POST' }),
}
