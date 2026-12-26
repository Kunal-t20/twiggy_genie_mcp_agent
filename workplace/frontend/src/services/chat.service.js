import { json, params, request } from './api'
const endpoint = '/api/chat/conversations'
const conversation = (id) => endpoint + '/' + encodeURIComponent(id)
export const chatApi = {
  list: (offset, signal) => json(endpoint + params({ offset, limit: 20 }), { signal }),
  create: () => json(endpoint, { method: 'POST' }),
  detail: (id, signal, before) => json(conversation(id) + params({ before, limit: 40 }), { signal }),
  stream: (id, action, signal) => {
    const [path, body] =
      action.kind === 'message'
        ? ['/messages', { message: action.message }]
        : ['/approve', { approval_id: action.approval_id, decision: action.decision }]
    return request(conversation(id) + path, { method: 'POST', body, signal, stream: true })
  },
}
