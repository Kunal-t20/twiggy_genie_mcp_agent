import { create } from 'zustand'
const initial = {
  activity: 'idle',
  controller: null,
  turn: null,
  recent: {},
  reconciliationId: null,
  notice: '',
}
function nextTurn(turn, event) {
  switch (event.event) {
    case 'message_start':
      return { ...turn, userMessageId: event.data.user_message_id }
    case 'message_end':
      return { ...turn, assistantMessageId: event.data.assistant_message_id }
    case 'text_delta':
      return { ...turn, text: turn.text + event.data.text }
    case 'tool_start': {
      const { tool, call_id, arguments: args } = event.data
      if (turn.tools.some((trace) => trace.id === call_id)) return turn
      return {
        ...turn,
        tools: [
          ...turn.tools,
          {
            id: call_id,
            name: tool,
            status: 'running',
            arguments: args,
            started: performance.now(),
          },
        ],
      }
    }
    case 'tool_end': {
      const { tool, call_id, status, code, ...result } = event.data
      const prior = turn.tools.find((trace) => trace.id === call_id)
      const finished = {
        id: call_id,
        name: tool,
        status: status === 'ok' ? 'ok' : 'error',
        arguments: prior?.arguments ?? {},
        code,
        result,
        duration: prior?.started === undefined ? undefined : Math.round(performance.now() - prior.started),
      }
      return {
        ...turn,
        tools: prior
          ? turn.tools.map((trace) => (trace.id === call_id ? finished : trace))
          : [...turn.tools, finished],
      }
    }
    case 'recommendations':
      return { ...turn, recommendations: event.data.items }
    case 'order_preview':
    case 'approval_required':
      return { ...turn, pending: event.data }
    case 'approval_invalidated':
      return { ...turn, pending: null, notice: 'The previous preview needs to be refreshed.' }
    case 'order_placed':
      return { ...turn, pending: null, order: { value: event.data.order, placed: true } }
    case 'order_status':
      return { ...turn, order: { value: event.data.order, placed: false } }
    case 'guardrail':
    case 'error':
      return { ...turn, error: event.data.message }
    default:
      return turn
  }
}
export const useChatStore = create((set) => ({
  ...initial,
  apply: (event) => set((state) => (state.turn && { turn: nextTurn(state.turn, event) }) || {}),
}))
export function resetChat() {
  useChatStore.getState().controller?.abort()
  useChatStore.setState(initial)
}
