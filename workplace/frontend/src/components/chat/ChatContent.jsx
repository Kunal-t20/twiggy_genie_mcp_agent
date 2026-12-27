import {
  ArrowUp,
  ArrowUpRight,
  BadgeIndianRupee,
  Clock3,
  Flame,
  Leaf,
  PackageSearch,
  ShoppingBag,
  Sparkles,
  Square,
} from 'lucide-react'
import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import Markdown from 'react-markdown'
import { money, statusLabel } from '../../utils/format'
import { DishCard } from '../restaurants/DishCard'
const prompts = [
  { Icon: Leaf, title: 'Vegetarian dinner', text: 'Find vegetarian dinner under ₹300.', tone: 'leaf' },
  { Icon: Sparkles, title: 'Jain-friendly food', text: 'Suggest Jain-friendly food.', tone: 'gold' },
  {
    Icon: Flame,
    title: 'Spicy and fast',
    text: 'Find spicy food arriving within 30 minutes.',
    tone: 'flame',
  },
  {
    Icon: BadgeIndianRupee,
    title: 'Lunch on a budget',
    text: 'Recommend a budget-friendly lunch.',
    tone: 'gold',
  },
  { Icon: ShoppingBag, title: 'What’s in my cart?', text: 'Show my cart.', tone: 'leaf' },
  { Icon: PackageSearch, title: 'Track delivery', text: 'Track my latest order.', tone: 'plum' },
]
export function Welcome({ name, disabled, send }) {
  const firstName = name?.trim().split(/\s+/)[0]
  return (
    <div className="chat-welcome">
      <section className="welcome-hero photo-panel">
        <div className="welcome-copy">
          <span className="eyebrow">
            <Sparkles size={15} /> Meet Genie
          </span>
          <h1>
            What are you <em>craving?</em>
          </h1>
          <p>
            {firstName ? 'Hi ' + firstName + '! ' : ''}Tell me what sounds good and I’ll help you find your
            next meal.
          </p>
        </div>
      </section>
      <section className="starter-section" aria-label="Suggested prompts">
        <h2>Try asking Genie</h2>
        <div className="prompt-grid">
          {prompts.map(({ Icon, title, text, tone }) => (
            <button key={title} className="prompt-card" disabled={disabled} onClick={() => send(text)}>
              <span className={'prompt-icon ' + tone}>
                <Icon size={19} />
              </span>
              <span>
                <strong>{title}</strong>
                <small>{text}</small>
              </span>
              <ArrowUpRight size={15} className="prompt-arrow" />
            </button>
          ))}
        </div>
      </section>
    </div>
  )
}
export function Composer({ send, stop, disabled, streaming }) {
  const [draft, setDraft] = useState('')
  const form = useRef(null)
  function submit(event) {
    event.preventDefault()
    if (disabled || !draft.trim()) return
    send(draft)
    setDraft('')
  }
  function keyboard(event) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      form.current?.requestSubmit()
    }
  }
  return (
    <div className="composer-area">
      <form className="composer" ref={form} onSubmit={submit}>
        <Sparkles size={19} className="composer-mark" />
        <label className="sr-only" htmlFor="genie-message">
          Message Genie
        </label>
        <textarea
          id="genie-message"
          rows={1}
          maxLength={2000}
          value={draft}
          placeholder="Ask Genie for anything food…"
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={keyboard}
        />
        {streaming ? (
          <button type="button" className="send-button stop" aria-label="Stop streaming" onClick={stop}>
            <Square size={16} />
          </button>
        ) : (
          <button
            type="submit"
            className="send-button"
            aria-label="Send message"
            disabled={disabled || !draft.trim()}
          >
            <ArrowUp size={22} />
          </button>
        )}
      </form>
      <p className="composer-note">
        Genie uses catalog labels for allergens. Kitchen cross-contact is unknown.
      </p>
    </div>
  )
}
function AssistantLink({ href, children }) {
  return /^\/genie\/[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(href ?? '') ? (
    <Link to={href}>{children}</Link>
  ) : children
}
export function AssistantText({ text }) {
  if (!text) return null
  return (
    <div className="assistant-message">
      <span className="assistant-avatar" aria-hidden>
        <Sparkles size={17} />
      </span>
      <div>
        <strong>Genie</strong>
        <div className="markdown">
          <Markdown skipHtml disallowedElements={['img']} components={{ a: AssistantLink }}>
            {text}
          </Markdown>
        </div>
      </div>
    </div>
  )
}
export function RichContent({ result }) {
  return (
    <>
      {Boolean(result.recommendations?.length) && (
        <section className="recommendations" aria-label="Recommended dishes">
          <h3>Recommended dishes</h3>
          <div className="recommendation-grid">
            {result.recommendations?.map((dish) => (
              <DishCard key={dish.id} dish={dish} compact />
            ))}
          </div>
        </section>
      )}
      {result.order && (
        <Link className="chat-order-card" to={'/orders/' + result.order.value.id}>
          <span className="icon-tile">
            <PackageSearch size={20} />
          </span>
          <div>
            <strong>{result.order.placed ? 'Order placed' : statusLabel(result.order.value.status)}</strong>
            <span>
              {result.order.value.restaurant_name} · {money(result.order.value.total)}
            </span>
          </div>
          <span className="order-eta">
            <Clock3 size={15} /> {result.order.value.eta.minutes} min est.
          </span>
          <ArrowUpRight size={17} />
        </Link>
      )}
    </>
  )
}
