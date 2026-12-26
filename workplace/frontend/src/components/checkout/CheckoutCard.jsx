import { AlertTriangle, Clock3, MapPin, ReceiptText, ShieldCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { dateTime, money } from '../../utils/format'
export function CheckoutCard({ preview, busy, stale, decide, refresh }) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    setNow(Date.now())
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [preview.expires_at])
  const expires = Date.parse(preview.expires_at)
  const expired = expires <= now
  const additional = preview.stage === 'additional'
  const warnings = preview.warnings.map(
    (warning) =>
      ({
        BUDGET_EXCEEDED: 'The total exceeds the applicable budget.',
        HIGH_VALUE_ORDER: 'This order requires high-value approval.',
      })[warning] ?? warning,
  )
  return (
    <section
      className="checkout-card"
      aria-label={additional ? 'Additional checkout approval' : 'Order preview'}
    >
      <header className="checkout-heading">
        <span className="icon-tile">
          <ReceiptText size={20} />
        </span>
        <div>
          <h3>{additional ? 'Confirm the additional approval' : 'Review your order'}</h3>
          <p>{preview.restaurant.name}</p>
        </div>
        {preview.additional_confirmation_required && (
          <span className="badge amber">{additional ? 'Step 2 of 2' : 'Step 1 of 2'}</span>
        )}
      </header>
      <ul className="receipt-lines">
        {preview.items.map((item) => (
          <li key={item.dish_id}>
            <div>
              <strong>{item.name}</strong>
              <p>
                {item.quantity} × {money(item.unit_price)}
              </p>
            </div>
            <strong>{money(item.line_total)}</strong>
          </li>
        ))}
      </ul>
      <div className="checkout-delivery">
        <span>
          <MapPin size={16} /> {preview.delivery.address}, {preview.delivery.city}
        </span>
        <span>
          <Clock3 size={16} /> About {preview.eta.minutes} min
          {preview.eta.uses_city_center ? ' · City-centre estimate' : ''}
        </span>
      </div>
      <div className="checkout-total">
        <div>
          <span>Applicable budget</span>
          <span>{money(preview.budget.effective_budget)}</span>
        </div>
        <div>
          <strong>Order total</strong>
          <strong>{money(preview.total)}</strong>
        </div>
      </div>
      {(preview.additional_confirmation_required || warnings.length > 0) && (
        <div className="notice warning">
          <AlertTriangle size={17} />
          <div>
            <strong>
              {preview.budget.exceeds_budget
                ? money(preview.budget.over_by) + ' over budget'
                : 'Additional approval required'}
            </strong>
            <p>
              {additional
                ? 'Confirm this exact total again to place the simulated order.'
                : 'Continuing opens a separate confirmation for this exact total.'}
            </p>
            {warnings
              .filter(
                (warning) =>
                  !preview.budget.exceeds_budget || warning !== 'The total exceeds the applicable budget.',
              )
              .map((warning) => (
                <p key={warning}>{warning}</p>
              ))}
          </div>
        </div>
      )}
      <p className="small muted">
        <Clock3 size={14} /> Expires {dateTime(preview.expires_at)}
      </p>
      {(expired || stale) && (
        <div className="notice warning" role="status">
          {expired ? 'This preview expired.' : 'Your cart changed.'} Request a fresh preview to continue.
        </div>
      )}
      <div className="checkout-actions">
        {expired || stale ? (
          <button type="button" className="button primary" disabled={busy} onClick={refresh}>
            Get fresh preview
          </button>
        ) : (
          <>
            <button
              type="button"
              className="button secondary"
              disabled={busy}
              onClick={() => decide('decline')}
            >
              Decline
            </button>
            <button
              type="button"
              className="button primary"
              disabled={busy}
              onClick={() => decide('approve')}
            >
              <ShieldCheck size={17} />
              {additional
                ? 'Confirm over-budget or high-value order'
                : preview.additional_confirmation_required
                  ? 'Continue to second approval'
                  : 'Confirm order'}
            </button>
          </>
        )}
      </div>
    </section>
  )
}
