import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowUpRight, ChefHat, Clock3, Cookie, Fish, Flame, Leaf, SearchX, Soup, Star } from 'lucide-react'
import { Link } from 'react-router-dom'
import { readKey } from '../services/api'
import { catalogApi } from '../services/restaurant.service'
import { useAuth } from '../hooks/useAuth'
import { CatalogFilters } from '../components/restaurants/CatalogFilters'
import { Empty, ErrorNotice, Pagination, Spinner } from '../components/ui/Primitives'
import { errorText } from '../utils/errors'
import { money } from '../utils/format'

const cuisineStyles = {
  'South Indian': [Soup, 'saffron'],
  'North Indian': [ChefHat, 'rose'],
  Chinese: [Flame, 'rose'],
  Seafood: [Fish, 'blue'],
  Biryani: [Soup, 'saffron'],
  Desserts: [Cookie, 'plum'],
  Healthy: [Leaf, 'green'],
  'Fast Food': [ChefHat, 'rose'],
}

function RestaurantCard({ match }) {
  const { restaurant, matching_dish: dish } = match
  const [Icon, theme] = cuisineStyles[restaurant.cuisine] ?? [ChefHat, 'saffron']
  return (
    <Link className="restaurant-card" to={'/restaurants/' + restaurant.id}>
      <div className={'category-illustration ' + theme}>
        <Icon size={38} strokeWidth={1.4} />
        <span className={'badge availability ' + (restaurant.is_open ? 'green' : '')}>
          {restaurant.is_open ? 'Open' : 'Closed'}
        </span>
      </div>
      <div className="restaurant-copy">
        <div className="restaurant-title">
          <h2>{restaurant.name}</h2>
          <ArrowUpRight size={17} />
        </div>
        <p>
          {restaurant.cuisine} · {restaurant.city}
        </p>
        <div className="restaurant-metrics">
          <span>
            <Star size={15} /> {restaurant.rating.toFixed(1)}
          </span>
          <span>
            <Clock3 size={15} /> {dish.eta.minutes} min est.
          </span>
        </div>
        <div className="featured-dish">
          <span>{dish.name}</span>
          <strong>{money(dish.price)}</strong>
        </div>
      </div>
    </Link>
  )
}

export function RestaurantsPage() {
  const { scope, profile } = useAuth()
  const [filters, setFilters] = useState({})
  const [offset, setOffset] = useState(0)
  const [formKey, setFormKey] = useState(0)
  const restaurants = useQuery({
    queryKey: readKey(scope, 'restaurants', filters, offset),
    queryFn: ({ signal }) => catalogApi.restaurants(filters, offset, signal),
  })
  return (
    <main className="content-page" id="main-content">
      <div className="page-heading">
        <span className="icon-tile">
          <ChefHat size={22} />
        </span>
        <h1>Discover restaurants</h1>
        <p>Explore menus filtered by your saved diet and allergen preferences.</p>
      </div>
      <CatalogFilters
        key={formKey}
        current={filters}
        profile={profile.data}
        submit={(next) => {
          setOffset(0)
          setFilters(next)
        }}
        reset={() => {
          setOffset(0)
          setFilters({})
          setFormKey((value) => value + 1)
        }}
      />
      {restaurants.isPending && <Spinner label="Finding restaurants…" />}
      {restaurants.isError && (
        <ErrorNotice retry={() => void restaurants.refetch()}>{errorText(restaurants.error)}</ErrorNotice>
      )}
      {restaurants.data?.items.length === 0 && (
        <Empty icon={<SearchX size={25} />} title="No restaurants match these filters">
          Try another cuisine, a higher price limit, or a different dish.
        </Empty>
      )}
      {restaurants.data && (
        <>
          <section className="restaurant-grid" aria-label="Restaurant results">
            {restaurants.data.items.map((match) => (
              <RestaurantCard key={match.restaurant.id} match={match} />
            ))}
          </section>
          <Pagination offset={offset} hasMore={restaurants.data.has_more} onChange={setOffset} />
        </>
      )}
    </main>
  )
}
