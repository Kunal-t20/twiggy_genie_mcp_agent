import { Check, ChevronDown, CircleAlert, LoaderCircle, Workflow } from 'lucide-react'
import { isRecord, money, statusLabel } from '../../utils/format'
const titles = {
  search_restaurants: 'Search restaurants',
  get_menu: 'Retrieve compatible menu',
  add_to_cart: 'Add to cart',
  view_cart: 'Check cart',
  update_cart_item: 'Update quantity',
  remove_cart_item: 'Remove from cart',
  clear_cart: 'Clear cart',
  preview_order: 'Prepare checkout preview',
  place_order: 'Place approved order',
  track_order: 'Track delivery',
  cancel_order: 'Cancel order',
}
const allowed = new Set([
  'name',
  'city',
  'cuisine',
  'dish',
  'dish_id',
  'restaurant_id',
  'order_id',
  'quantity',
  'budget',
  'max_price',
  'min_rating',
  'max_eta_minutes',
  'max_total',
  'diet',
  'exclude_allergens',
  'open_only',
  'limit',
  'offset',
  'min_spice_level',
])
const secretPattern =
  /AIza[A-Za-z0-9_-]{35}|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+|bearer\s+\S+|postgres(?:ql)?(?:\+\w+)?:\/\//i
function safeValue(value) {
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  if (typeof value === 'string' && !secretPattern.test(value)) return value.slice(0, 100)
  if (Array.isArray(value)) {
    const items = value.slice(0, 10).flatMap((item) => {
      const safe = typeof item === 'string' ? safeValue(item) : undefined
      return safe ? [safe] : []
    })
    return items.length ? items.join(', ') : undefined
  }
}
function argumentsFor(args) {
  const limits = isRecord(args.constraints) ? args.constraints : {}
  return Object.entries({ ...args, ...limits }).flatMap(([key, value]) => {
    const safe = allowed.has(key) ? safeValue(value) : undefined
    return safe === undefined ? [] : [[statusLabel(key), safe]]
  })
}
function resultLabel(trace) {
  if (trace.status === 'running') return 'Running'
  if (trace.status === 'error') return 'Failed'
  const parts = []
  if (typeof trace.result?.count === 'number')
    parts.push(trace.result.count + (trace.result.count === 1 ? ' item' : ' items'))
  if (typeof trace.result?.total === 'number') parts.push(money(trace.result.total))
  if (typeof trace.result?.order_status === 'string' && /^[A-Z_]+$/.test(trace.result.order_status)) {
    parts.push(statusLabel(trace.result.order_status))
  }
  return parts.length ? parts.join(' · ') : 'Completed'
}
export function storedTrace(message) {
  const detail = message.details
  return {
    id: String(message.id),
    name: typeof detail.tool === 'string' ? detail.tool : '',
    status: detail.status === 'ok' ? 'ok' : 'error',
    arguments: isRecord(detail.arguments) ? detail.arguments : {},
    result: isRecord(detail.result) ? detail.result : undefined,
    code: typeof detail.code === 'string' ? detail.code : undefined,
  }
}
export function ToolActivity({ trace }) {
  const args = argumentsFor(trace.arguments)
  const name = Object.hasOwn(titles, trace.name) ? trace.name : 'unknown'
  const result = resultLabel(trace)
  return (
    <details className="tool-activity">
      <summary>
        <span className="tool-icon">
          <Workflow size={15} />
        </span>
        <span className="tool-name">
          {titles[name] ?? 'Tool request'}
          <small>{name}</small>
        </span>
        <span className={'tool-status ' + trace.status}>
          {trace.status === 'running' ? (
            <LoaderCircle size={14} className="spin" />
          ) : trace.status === 'ok' ? (
            <Check size={14} />
          ) : (
            <CircleAlert size={14} />
          )}
          {result}
        </span>
        <ChevronDown size={15} className="tool-chevron" />
      </summary>
      <div className="tool-details">
        {args.length > 0 ? (
          <dl>
            {args.map(([key, value]) => (
              <div key={key}>
                <dt>{key}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <p>No displayable arguments.</p>
        )}
        {trace.code && /^[A-Z_]+$/.test(trace.code) && (
          <p>
            Result code <code>{trace.code}</code>
          </p>
        )}
        {trace.duration !== undefined && <p>{trace.duration} ms observed in browser</p>}
      </div>
    </details>
  )
}
