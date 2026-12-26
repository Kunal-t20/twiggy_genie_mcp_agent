import { MapPinOff } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Brand, Empty } from '../components/ui/Primitives'

export function NotFoundPage() {
  return (
    <main className="not-found">
      <Link to="/" aria-label="Twiggy home">
        <Brand />
      </Link>
      <Empty icon={<MapPinOff size={24} />} title="Page not found">
        <Link className="text-button" to="/">
          Back to Twiggy
        </Link>
      </Empty>
    </main>
  )
}
