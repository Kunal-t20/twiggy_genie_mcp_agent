import { ArrowRight, MapPin, Minus, Plus, ReceiptText, ShoppingBag, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useMatch } from 'react-router-dom'
import { useCart } from '../../hooks/useCart'
import { useChat } from '../../hooks/useChat'
import { money } from '../../utils/format'
import { errorText } from '../../utils/errors'
import { Dialog, Empty, ErrorNotice, Spinner } from '../ui/Primitives'
export function CartPanel({ drawer = false }) {
  const { data: cart, isPending, isError, error, refetch, change, mutation, locked } = useCart()
  const { send } = useChat()
  const match = useMatch('/genie/:conversationId')
  const [confirm, setConfirm] = useState(false)
  const count = cart?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0
  return (
    <section className={'cart-panel' + (drawer ? ' cart-panel-drawer' : '')} aria-label="Shopping cart">
      {!drawer && (
        <div className="cart-title">
          <span className="icon-tile">
            <ShoppingBag size={19} />
          </span>
          <div>
            <h2>Your cart</h2>
            <p>{count === 1 ? '1 item' : count + ' items'}</p>
          </div>
        </div>
      )}
      {isPending && <Spinner label="Loading cart…" />}
      {isError && <ErrorNotice retry={() => void refetch()}>{errorText(error)}</ErrorNotice>}
      {mutation.error && <ErrorNotice>{errorText(mutation.error)}</ErrorNotice>}
      {cart && cart.items.length === 0 && (
        <Empty icon={<ShoppingBag size={25} />} title="Your cart is empty">
          Ask Genie for a recommendation or add a dish from a menu.
        </Empty>
      )}
      {cart && cart.items.length > 0 && (
        <>
          <div className="cart-restaurant">
            <MapPin size={15} />
            <div>
              <strong>{cart.restaurant?.name}</strong>
              <small>
                {cart.restaurant?.cuisine} · {cart.restaurant?.city}
              </small>
            </div>
          </div>
          <ul className="cart-lines">
            {cart.items.map((item) => (
              <li key={item.dish_id}>
                <div className="cart-line-title">
                  <strong>{item.name}</strong>
                  <span>{money(item.line_total)}</span>
                </div>
                <div className="cart-line-controls">
                  <div className="stepper">
                    <button
                      type="button"
                      aria-label={'Decrease ' + item.name}
                      disabled={locked || item.quantity <= 1}
                      onClick={() =>
                        change({ kind: 'quantity', id: item.dish_id, quantity: item.quantity - 1 })
                      }
                    >
                      <Minus size={14} />
                    </button>
                    <span aria-label="Quantity">{item.quantity}</span>
                    <button
                      type="button"
                      aria-label={'Increase ' + item.name}
                      disabled={locked || item.quantity >= 99}
                      onClick={() =>
                        change({ kind: 'quantity', id: item.dish_id, quantity: item.quantity + 1 })
                      }
                    >
                      <Plus size={14} />
                    </button>
                  </div>
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={'Remove ' + item.name}
                    disabled={locked}
                    onClick={() => change({ kind: 'remove', id: item.dish_id })}
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
              </li>
            ))}
          </ul>
          {cart.issues.map((issue) => (
            <ErrorNotice key={issue.dish_id + issue.code}>
              <strong>{cart.items.find((item) => item.dish_id === issue.dish_id)?.name ?? issue.dish_id}</strong>
              <p>{issue.message}</p>
            </ErrorNotice>
          ))}
          <button className="text-button clear-cart" disabled={locked} onClick={() => setConfirm(true)}>
            Clear cart
          </button>
        </>
      )}
      {cart && (
        <div className="cart-bottom">
          <div className="cart-totals">
            <div>
              <span>Budget</span>
              <span>{money(cart.budget.effective_budget)}</span>
            </div>
            <div className="cart-total">
              <strong>Total</strong>
              <strong>{money(cart.total)}</strong>
            </div>
            {cart.budget.exceeds_budget && (
              <p className="notice warning">{money(cart.budget.over_by)} over budget</p>
            )}
          </div>
          <button
            className="button primary review-button"
            disabled={!cart.items.length || locked || cart.issues.length > 0}
            onClick={() => void send('Checkout.', match?.params.conversationId)}
          >
            <ReceiptText size={17} /> Review order <ArrowRight size={16} className="ml-auto" />
          </button>
          <p className="cart-footnote">You’ll review and approve before placing your order.</p>
        </div>
      )}
      {confirm && (
        <Dialog title="Clear your cart?" close={() => setConfirm(false)}>
          <p>Remove all items from your cart.</p>
          <div className="dialog-actions">
            <button className="button secondary" onClick={() => setConfirm(false)}>
              Keep items
            </button>
            <button
              className="button destructive"
              disabled={locked}
              onClick={() => {
                change({ kind: 'clear' })
                setConfirm(false)
              }}
            >
              Clear cart
            </button>
          </div>
        </Dialog>
      )}
    </section>
  )
}
