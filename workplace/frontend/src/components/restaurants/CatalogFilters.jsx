import { Search, SlidersHorizontal } from 'lucide-react'
import { Link } from 'react-router-dom'
import { cities, cuisines, dietLabel } from '../../types/api'

export function CatalogFilters({ current = {}, submit, reset, profile, menu = false }) {
  function apply(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (key) => String(form.get(key) ?? '').trim() || undefined
    const number = (key) => {
      const value = text(key)
      return value === undefined ? undefined : Number(value)
    }
    const filters = { dish: text('dish'), max_price: number('max_price') }
    submit(
      menu
        ? filters
        : {
            ...filters,
            name: text('name'),
            cuisine: text('cuisine'),
            city: text('city'),
            min_rating: number('min_rating'),
            max_eta_minutes: number('max_eta_minutes'),
            open_only: form.has('open_only'),
          },
    )
  }

  return (
    <form onSubmit={apply} className="catalog-filters paper">
      <div className="filter-title">
        <SlidersHorizontal size={18} />
        <h2>Filters</h2>
        {profile && (
          <Link className="badge green ml-auto" to="/profile" title="Edit your diet and allergen exclusions">
            {dietLabel(profile.diet)} · Edit preferences
          </Link>
        )}
      </div>
      <div className="filter-fields">
        {!menu && (
          <>
            <label>
              Restaurant name
              <input name="name" placeholder="Search by name" maxLength={100} defaultValue={current.name} />
            </label>
            <label>
              Cuisine
              <select name="cuisine" defaultValue={current.cuisine ?? ''}>
                <option value="">All cuisines</option>
                {cuisines.map((value) => (
                  <option key={value}>{value}</option>
                ))}
              </select>
            </label>
          </>
        )}
        <label>
          Dish keyword
          <input name="dish" placeholder="e.g. dosa" maxLength={100} defaultValue={current.dish} />
        </label>
        <label>
          Max dish price (₹)
          <input
            type="number"
            name="max_price"
            placeholder="Any price"
            min={0}
            max={2147483647}
            step={1}
            defaultValue={current.max_price}
          />
        </label>
        {!menu && (
          <>
            <label>
              Minimum rating
              <input
                type="number"
                name="min_rating"
                placeholder="Any rating"
                min={0}
                max={5}
                step={0.1}
                defaultValue={current.min_rating}
              />
            </label>
            <label>
              Max delivery (min)
              <input
                type="number"
                name="max_eta_minutes"
                placeholder="Any time"
                min={1}
                max={100000}
                step={1}
                defaultValue={current.max_eta_minutes}
              />
            </label>
            <label>
              City
              <select name="city" defaultValue={current.city ?? ''}>
                <option value="">My delivery city</option>
                {cities.map((city) => (
                  <option key={city}>{city}</option>
                ))}
              </select>
            </label>
          </>
        )}
      </div>
      <div className="filter-actions">
        {!menu && (
          <label className="checkbox-chip">
            <input type="checkbox" name="open_only" defaultChecked={current.open_only ?? true} />
            Open now
          </label>
        )}
        <div className="flex items-center gap-2 ml-auto">
          <button type="button" className="button ghost" onClick={reset}>
            Reset
          </button>
          <button type="submit" className="button primary">
            <Search size={16} /> Apply filters
          </button>
        </div>
      </div>
    </form>
  )
}
