import {
  ChefHat,
  ChevronDown,
  History,
  Leaf,
  LogOut,
  MapPin,
  Menu,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  ReceiptText,
  ShoppingBag,
  Sparkles,
  UserRound,
} from 'lucide-react'
import { Link, NavLink, Outlet, useLocation, useMatch } from 'react-router-dom'
import { useConversations } from '../../hooks/useChat'
import { useAuth } from '../../hooks/useAuth'
import { useCart } from '../../hooks/useCart'
import { useUiStore } from '../../stores/ui.store'
import { useChatStore } from '../../stores/chat.store'
import { allergenLabel, dietLabel } from '../../types/api'
import { dateTime, money } from '../../utils/format'
import { Brand, Dialog, ErrorNotice, Spinner } from '../ui/Primitives'
import { CartPanel } from '../cart/CartPanel'
const links = [
  { path: '/genie', label: 'Genie chat', Icon: Sparkles },
  { path: '/restaurants', label: 'Restaurants', Icon: ChefHat },
  { path: '/orders', label: 'Orders', Icon: ReceiptText },
]
function Navigation({ mobile = false }) {
  const collapsed = useUiStore((state) => state.navCollapsed) && !mobile
  const activity = useChatStore((state) => state.activity)
  const { profile, signOut } = useAuth()
  const conversations = useConversations()
  const location = useLocation()
  const close = () => useUiStore.setState({ drawer: null })
  return (
    <div className={'navigation' + (collapsed ? ' compact' : '')}>
      {!mobile && (
        <div className="sidebar-brand">
          <Link to="/" aria-label="Twiggy home">
            <Brand />
          </Link>
          <button
            className="icon-button nav-collapse"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            onClick={() => useUiStore.setState({ navCollapsed: !collapsed })}
          >
            {collapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}
          </button>
        </div>
      )}
      <Link
        to="/genie"
        className="button new-chat"
        aria-disabled={activity === 'creating'}
        title="New chat"
        onClick={(event) => {
          if (activity === 'creating') event.preventDefault()
          close()
        }}
      >
        <Plus size={19} />
        <span>New chat</span>
      </Link>
      <nav className="main-nav" aria-label="Workspace">
        <p className="nav-label">Workspace</p>
        {links.map(({ path, label, Icon }) => (
          <NavLink
            key={path}
            to={path}
            title={label}
            onClick={close}
            className={({ isActive }) => (isActive ? 'nav-item active' : 'nav-item')}
          >
            <Icon size={19} />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>
      <section className="chat-history" aria-label="Recent chats">
        <p className="nav-label">
          <History size={14} /> Recent chats
        </p>
        {conversations.isPending && <p className="nav-placeholder">Loading chats…</p>}
        {conversations.isError && (
          <button className="text-button nav-placeholder" onClick={() => void conversations.refetch()}>
            Refresh conversations
          </button>
        )}
        {conversations.isSuccess && !conversations.data.pages[0]?.length && (
          <p className="nav-placeholder">No conversations yet</p>
        )}
        {conversations.data?.pages.flat().map((conversation) => (
          <Link
            className={
              'history-item' + (location.pathname === '/genie/' + conversation.id ? ' selected' : '')
            }
            key={conversation.id}
            to={'/genie/' + conversation.id}
            onClick={close}
          >
            <MessageSquare size={15} />
            <span>Chat · {dateTime(conversation.created_at)}</span>
          </Link>
        ))}
        {conversations.hasNextPage && (
          <button
            className="text-button nav-placeholder"
            disabled={conversations.isFetchingNextPage}
            onClick={() => void conversations.fetchNextPage()}
          >
            More conversations <ChevronDown size={14} />
          </button>
        )}
      </section>
      <div className="nav-bottom">
        {profile.data && (
          <Link to="/profile" className="preferences-card" onClick={close}>
            <span className="preferences-title">
              <Leaf size={15} /> Your preferences
            </span>
            <span>
              {dietLabel(profile.data.diet)} · {money(profile.data.default_budget)} budget
            </span>
            {profile.data.allergens.length > 0 && (
              <small>Excludes {profile.data.allergens.map(allergenLabel).join(', ')}</small>
            )}
          </Link>
        )}
        <div className="profile-nav">
          <NavLink to="/profile" title="Profile" className="nav-profile-link" onClick={close}>
            <span className="avatar">
              {profile.data?.name.trim()[0]?.toUpperCase() ?? <UserRound size={17} />}
            </span>
            <span className="nav-profile-name">
              <strong>{profile.data?.name ?? 'My profile'}</strong>
              <small>Account settings</small>
            </span>
          </NavLink>
          <button className="icon-button" title="Sign out" aria-label="Sign out" onClick={() => signOut()}>
            <LogOut size={17} />
          </button>
        </div>
      </div>
    </div>
  )
}
export function AppShell() {
  const { pathname } = useLocation()
  const isGenie = Boolean(useMatch('/genie/*'))
  const isOrders = pathname.startsWith('/orders')
  const { profile } = useAuth()
  const { data: cart } = useCart()
  const { drawer, navCollapsed } = useUiStore()
  const count = cart?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0
  const close = () => useUiStore.setState({ drawer: null })
  const section = isGenie
    ? 'Genie'
    : isOrders
      ? 'Orders'
      : pathname === '/profile'
        ? 'Preferences'
        : 'Restaurants'
  return (
    <div className={'workspace' + (navCollapsed ? ' compact-shell' : '')}>
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>
      <aside className="desktop-nav">
        <Navigation />
      </aside>
      <div className="workspace-main">
        <header className="topbar">
          <div className="topbar-left">
            <button
              className="icon-button mobile-navigation"
              aria-label="Open navigation"
              onClick={() => useUiStore.setState({ drawer: 'navigation' })}
            >
              <Menu size={22} />
            </button>
            <span className="topbar-mark">
              <Sparkles size={18} />
            </span>
            <div>
              <strong>{section}</strong>
              {isGenie && <small>AI food assistant</small>}
            </div>
          </div>
          <div className="topbar-right">
            {profile.data && (
              <Link
                to="/profile"
                className="location-pill"
                aria-label={'Delivery city: ' + profile.data.city}
              >
                <MapPin size={16} />
                {profile.data.city}
              </Link>
            )}
            <button
              aria-label="Open cart"
              className={'button secondary topbar-cart' + (isGenie ? ' genie-cart-button' : '')}
              onClick={() => useUiStore.setState({ drawer: 'cart' })}
            >
              <ShoppingBag size={17} />
              <span>Cart</span>
              <span className="count-pill">{count}</span>
            </button>
          </div>
        </header>
        {profile.isPending ? (
          <div className="shell-status">
            <Spinner label="Restoring session…" />
          </div>
        ) : profile.isError ? (
          <div className="shell-status">
            <ErrorNotice retry={() => void profile.refetch()}>Could not load your profile.</ErrorNotice>
          </div>
        ) : (
          <div className={'workspace-body' + (isGenie ? ' with-cart' : '')}>
            <Outlet />
            {isGenie && (
              <aside className="desktop-cart">
                <CartPanel />
              </aside>
            )}
          </div>
        )}
      </div>
      {drawer === 'navigation' && (
        <Dialog title="Workspace" close={close} drawer>
          <Navigation mobile />
        </Dialog>
      )}
      {drawer === 'cart' && (
        <Dialog title="Your cart" close={close} drawer>
          <CartPanel drawer />
        </Dialog>
      )}
    </div>
  )
}
