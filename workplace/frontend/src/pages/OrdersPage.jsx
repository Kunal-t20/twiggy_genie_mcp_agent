import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowUpRight, Clock3, ReceiptText } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useAuthStore } from '../stores/auth.store'
import { readKey } from '../services/api'
import { orderApi } from '../services/order.service'
import { Empty, ErrorNotice, Pagination, Spinner } from '../components/ui/Primitives'
import { dateTime, money, statusLabel } from '../utils/format'
import { errorText } from '../utils/errors'

export function OrdersPage() {
  const scope = useAuthStore((state) => state.scope)
  const [offset, setOffset] = useState(0)
  const orders = useQuery({
    queryKey: readKey(scope, 'orders', offset),
    queryFn: ({ signal }) => orderApi.list(offset, signal),
  })
  return (
    <main className="content-page narrow-page" id="main-content">
      <div className="page-heading">
        <span className="icon-tile">
          <ReceiptText size={22} />
        </span>
        <h1>Your orders</h1>
        <p>Look up past orders and track your latest delivery.</p>
      </div>
      {orders.isPending && <Spinner label="Loading orders…" />}
      {orders.isError && (
        <ErrorNotice retry={() => void orders.refetch()}>{errorText(orders.error)}</ErrorNotice>
      )}
      {orders.data?.items.length === 0 && (
        <Empty icon={<ReceiptText size={25} />} title="No orders yet">
          <Link className="text-button" to="/genie">
            Start an order with Genie
          </Link>
        </Empty>
      )}
      {orders.data && (
        <>
          <div className="orders-list">
            {orders.data.items.map((order) => (
              <Link className="order-list-card paper" key={order.id} to={'/orders/' + order.id}>
                <span className="icon-tile">
                  <ReceiptText size={20} />
                </span>
                <div>
                  <h2>{order.restaurant_name}</h2>
                  <p>{order.items.map((item) => item.quantity + ' × ' + item.name).join(', ')}</p>
                  <small>
                    <Clock3 size={14} />
                    {dateTime(order.created_at)}
                  </small>
                </div>
                <div className="order-list-total">
                  <strong>{money(order.total)}</strong>
                  <span className={'badge ' + (order.status === 'CANCELLED' ? 'amber' : 'green')}>
                    {statusLabel(order.status)}
                  </span>
                </div>
                <ArrowUpRight size={17} />
              </Link>
            ))}
          </div>
          <Pagination offset={offset} hasMore={orders.data.has_more} onChange={setOffset} />
        </>
      )}
    </main>
  )
}
