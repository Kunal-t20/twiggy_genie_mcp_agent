import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, ChefHat, SearchX, Star } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { readKey } from '../services/api'
import { catalogApi } from '../services/restaurant.service'
import { useAuth } from '../hooks/useAuth'
import { CatalogFilters } from '../components/restaurants/CatalogFilters'
import { DishCard } from '../components/restaurants/DishCard'
import { Empty, ErrorNotice, Pagination, Spinner } from '../components/ui/Primitives'
import { errorText } from '../utils/errors'

function Menu({ id }) {
  const { scope, profile } = useAuth()
  const [filters, setFilters] = useState({})
  const [offset, setOffset] = useState(0)
  const [formKey, setFormKey] = useState(0)
  const menu = useQuery({
    queryKey: readKey(scope, 'menu', id, filters, offset),
    queryFn: ({ signal }) => catalogApi.menu(id, filters, offset, signal),
  })
  const restaurant = menu.data?.restaurant
  return (
    <main className="content-page" id="main-content">
      <Link to="/restaurants" className="back-link">
        <ArrowLeft size={17} /> All restaurants
      </Link>
      <div className="page-heading">
        <span className="icon-tile">
          <ChefHat size={22} />
        </span>
        <h1>{restaurant?.name ?? 'Restaurant menu'}</h1>
        {restaurant && (
          <div className="menu-summary">
            <span>
              {restaurant.cuisine} · {restaurant.city}
            </span>
            <span>
              <Star size={16} /> {restaurant.rating.toFixed(1)}
            </span>
            <span className={'badge ' + (restaurant.is_open ? 'green' : 'amber')}>
              {restaurant.is_open ? 'Open' : 'Closed'}
            </span>
            <span>{restaurant.open_hours}</span>
          </div>
        )}
      </div>
      <CatalogFilters
        menu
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
      <p className="catalog-safety">
        Allergens are based on catalog labels. Kitchen cross-contact is unknown.
      </p>
      {menu.isPending && <Spinner label="Loading menu…" />}
      {menu.isError && <ErrorNotice retry={() => void menu.refetch()}>{errorText(menu.error)}</ErrorNotice>}
      {menu.data?.items.length === 0 && (
        <Empty icon={<SearchX size={25} />} title="No compatible dishes found" />
      )}
      {menu.data && (
        <>
          <section className="dish-grid" aria-label="Menu dishes">
            {menu.data.items.map((dish) => (
              <DishCard key={dish.id} dish={dish} available={restaurant?.is_open} />
            ))}
          </section>
          <Pagination offset={offset} hasMore={menu.data.has_more} onChange={setOffset} />
        </>
      )}
    </main>
  )
}

export function RestaurantMenuPage() {
  const { restaurantId } = useParams()
  return <Menu key={restaurantId} id={restaurantId} />
}
