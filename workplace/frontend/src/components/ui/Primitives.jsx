import { AlertCircle, ArrowLeft, ArrowRight, LoaderCircle, Utensils } from 'lucide-react'
import { useEffect, useRef } from 'react'
export function Brand() {
  return (
    <span className="brand">
      <span className="brand-mark">
        <Utensils size={19} strokeWidth={2.2} />
      </span>
      <span>
        twiggy<span className="brand-dot">.</span>
      </span>
    </span>
  )
}
export function Spinner({ label = 'Loading…' }) {
  return (
    <p className="loading" role="status">
      <LoaderCircle size={18} className="spin" />
      {label}
    </p>
  )
}
export function ErrorNotice({ children, retry }) {
  return (
    <div className="notice danger" role="alert">
      <AlertCircle size={18} />
      <div>
        {children}
        {retry && (
          <button className="text-button notice-action" onClick={retry}>
            Try again
          </button>
        )}
      </div>
    </div>
  )
}
export function Empty({ icon, title, children }) {
  return (
    <div className="empty">
      <span className="empty-icon">{icon}</span>
      <h3>{title}</h3>
      {children && <div>{children}</div>}
    </div>
  )
}
export function Dialog({ title, children, close, drawer = false }) {
  const dialog = useRef(null)
  useEffect(() => {
    const element = dialog.current
    if (element && !element.open) element.showModal()
    return () => element?.close()
  }, [])
  return (
    <dialog
      ref={dialog}
      className={drawer ? 'dialog drawer' : 'dialog'}
      onCancel={(event) => {
        event.preventDefault()
        close()
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) close()
      }}
      aria-label={title}
    >
      <div className="dialog-content">
        <header>
          <h2>{title}</h2>
          <button type="button" className="icon-button" onClick={close} aria-label="Close">
            <span aria-hidden>×</span>
          </button>
        </header>
        {children}
      </div>
    </dialog>
  )
}
export function Pagination({ offset, hasMore, onChange }) {
  if (!offset && !hasMore) return null
  return (
    <nav className="pagination" aria-label="Pagination">
      <button
        className="button secondary"
        disabled={offset === 0}
        onClick={() => onChange(Math.max(0, offset - 12))}
      >
        <ArrowLeft size={16} /> Previous
      </button>
      <span>Page {Math.floor(offset / 12) + 1}</span>
      <button className="button secondary" disabled={!hasMore} onClick={() => onChange(offset + 12)}>
        Next <ArrowRight size={16} />
      </button>
    </nav>
  )
}
