import { useRef, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Clock3, MapPin, PackageCheck, ReceiptText, Truck } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { useOrderTracking, canCancel } from '../hooks/useOrderTracking'
import { useAuthStore } from '../stores/auth.store'
import { readKey } from '../services/api'
import { orderApi } from '../services/order.service'
import { orderStatuses } from '../types/api'
import { Dialog, ErrorNotice, Spinner } from '../components/ui/Primitives'
import { dateTime, money, statusLabel } from '../utils/format'
import { errorText } from '../utils/errors'

function OrderDetails({ id }) {
  const scope = useAuthStore((state) => state.scope)
  const cache = useQueryClient()
  const query = useOrderTracking(id)
  const [confirm, setConfirm] = useState(false)
  const pending = useRef(false)
  const cancel = useMutation({
    mutationFn: () => orderApi.cancel(id),
    onSuccess: (order) => {
      if (scope === useAuthStore.getState().scope) cache.setQueryData(readKey(scope, 'order', id), order)
    },
    onSettled: async () => {
      try {
        await Promise.all([
          cache.invalidateQueries({ queryKey: readKey(scope, 'order', id) }),
          cache.invalidateQueries({ queryKey: readKey(scope, 'orders') }),
        ])
      } finally {
        pending.current = false
      }
    },
  })
  const order = query.data

  return (
    <main className="content-page narrow-page" id="main-content">
      <Link to="/orders" className="back-link">
        <ArrowLeft size={17} /> All orders
      </Link>
      <div className="page-heading">
        <span className="icon-tile">
          <PackageCheck size={22} />
        </span>
        <h1>{order?.restaurant_name ?? 'Order details'}</h1>
        {order && <p className="mono order-id">Order {order.id}</p>}
      </div>
      {query.isPending && <Spinner label="Tracking order…" />}
      {query.isError && (
        <ErrorNotice retry={() => void query.refetch()}>{errorText(query.error)}</ErrorNotice>
      )}
      {cancel.error && <ErrorNotice>{errorText(cancel.error)}</ErrorNotice>}
      {order && (
        <>
          <section className="paper order-section" aria-label="Delivery status">
            <div className="section-title">
              <Truck size={20} />
              <h2>Delivery status</h2>
              <span className={'badge ml-auto ' + (order.status === 'CANCELLED' ? 'amber' : 'green')}>
                {statusLabel(order.status)}
              </span>
            </div>
            <ol className="timeline">
              {orderStatuses
                .filter((status) =>
                  order.status === 'CANCELLED'
                    ? order.status_history.some((event) => event.status === status)
                    : status !== 'CANCELLED',
                )
                .map((status) => {
                  const event = order.status_history.find((entry) => entry.status === status)
                  return (
                    <li
                      key={status}
                      className={event ? 'complete' : ''}
                      aria-current={status === order.status ? 'step' : undefined}
                    >
                      <span className="timeline-dot" />
                      <div>
                        <strong>{statusLabel(status)}</strong>
                        {event && <time dateTime={event.at}>{dateTime(event.at)}</time>}
                      </div>
                    </li>
                  )
                })}
            </ol>
            <p className="small muted">
              {canCancel(order)
                ? 'Cancellation is available until dispatch.'
                : 'Cancellation is unavailable for this status.'}
            </p>
            {canCancel(order) && (
              <button
                type="button"
                className="button secondary destructive-text"
                disabled={cancel.isPending}
                onClick={() => setConfirm(true)}
              >
                {cancel.isPending ? 'Cancelling…' : 'Cancel order'}
              </button>
            )}
            {order.cancellation_reason && <p className="small">{order.cancellation_reason}</p>}
          </section>
          <section className="paper order-section" aria-label="Order summary">
            <div className="section-title">
              <ReceiptText size={20} />
              <h2>Order summary</h2>
            </div>
            <ul className="receipt-lines">
              {order.items.map((item) => (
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
            <div className="checkout-total">
              <div>
                <strong>Order total</strong>
                <strong>{money(order.total)}</strong>
              </div>
            </div>
            <div className="checkout-delivery">
              <span>
                <MapPin size={16} />
                {order.delivery.address}, {order.delivery.city}
              </span>
              <span>
                <Clock3 size={16} />
                {order.eta.minutes} min estimate at checkout
              </span>
            </div>
          </section>
        </>
      )}
      {confirm && (
        <Dialog title="Cancel this order?" close={() => setConfirm(false)}>
          <p>
            Cancel the order from {order?.restaurant_name} for {money(order?.total ?? 0)}?
          </p>
          <div className="dialog-actions">
            <button className="button secondary" onClick={() => setConfirm(false)}>
              Keep order
            </button>
            <button
              className="button destructive"
              disabled={cancel.isPending || !order || !canCancel(order)}
              onClick={() => {
                if (pending.current) return
                pending.current = true
                cancel.mutate()
                setConfirm(false)
              }}
            >
              Confirm cancellation
            </button>
          </div>
        </Dialog>
      )}
    </main>
  )
}

export function OrderDetailsPage() {
  const { orderId } = useParams()
  return <OrderDetails key={orderId} id={orderId} />
}
