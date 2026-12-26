import { json, params } from './api'
export const catalogApi = {
  restaurants: (filters, offset, signal) =>
    json('/api/restaurants' + params({ ...filters, offset, limit: 12 }), { signal }),
  menu: (id, filters, offset, signal) =>
    json('/api/restaurants/' + encodeURIComponent(id) + '/menu' + params({ ...filters, offset, limit: 12 }), {
      signal,
    }),
}
