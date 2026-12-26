import { ArrowRight, Leaf, ListChecks, ShieldCheck, Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Brand } from '../components/ui/Primitives'
import { useAuthStore } from '../stores/auth.store'
const features = [
  {
    Icon: Leaf,
    title: 'Built around your taste',
    copy: 'Find dishes that fit your diet, allergen exclusions, and budget.',
  },
  {
    Icon: ListChecks,
    title: 'See Genie at work',
    copy: 'Follow the real searches, cart updates, and delivery checks behind each answer.',
  },
  {
    Icon: ShieldCheck,
    title: 'Review every order',
    copy: 'See the total and delivery details, then decide whether to place the order.',
  },
]
export function LandingPage() {
  const token = useAuthStore((state) => state.token)
  return (
    <div className="landing">
      <header className="landing-nav">
        <Link to="/" aria-label="Twiggy home">
          <Brand />
        </Link>
        <nav aria-label="Account">
          {token ? (
            <Link className="button primary" to="/genie">
              Open Genie <ArrowRight size={17} />
            </Link>
          ) : (
            <>
              <Link className="button ghost" to="/login">
                Sign in
              </Link>
              <Link className="button primary" to="/signup">
                Create account
              </Link>
            </>
          )}
        </nav>
      </header>
      <main className="landing-main">
        <section className="landing-hero photo-panel">
          <div className="landing-hero-text">
            <span className="eyebrow">
              <Sparkles size={16} /> Order with Genie
            </span>
            <h1>
              Good food starts with <em>a conversation.</em>
            </h1>
            <p>
              Tell Genie what you’re craving. Find food that fits your taste, see what goes in your cart, and
              approve the order when you’re ready.
            </p>
            <Link className="button primary" to={token ? '/genie' : '/login'} state={{ from: '/genie' }}>
              Start ordering <ArrowRight size={18} />
            </Link>
          </div>
        </section>
        <section className="landing-features" aria-label="How Twiggy works">
          {features.map(({ Icon, title, copy }) => (
            <article key={title}>
              <span className="icon-tile">
                <Icon size={21} />
              </span>
              <div>
                <h2>{title}</h2>
                <p>{copy}</p>
              </div>
            </article>
          ))}
        </section>
      </main>
      <footer className="landing-footer">
        Twiggy <span>·</span> Powered by Genie
      </footer>
    </div>
  )
}
