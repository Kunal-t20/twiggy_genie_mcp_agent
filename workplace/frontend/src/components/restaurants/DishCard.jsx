import { Clock3, Flame, Leaf, Plus, Soup } from 'lucide-react'
import { useCart } from '../../hooks/useCart'
import { allergenLabel, dietLabel } from '../../types/api'
import { money } from '../../utils/format'
import { errorText } from '../../utils/errors'
import { ErrorNotice } from '../ui/Primitives'
export function DishCard({ dish, available = true, compact = false }) {
  const { change, mutation, locked } = useCart()
  const confirmed = mutation.isSuccess
  return (
    <article data-dish-id={dish.id} className={'dish-card' + (compact ? ' compact-dish' : '')}>
      <div className="dish-header">
        <span className="food-thumb">
          <Soup size={23} />
        </span>
        <div>
          <h3>{dish.name}</h3>
          {compact && dish.restaurant_name && <p className="small muted">{dish.restaurant_name}</p>}
          <div className="dish-meta">
            <span className={'badge ' + (dish.veg_type === 'veg' ? 'green' : '')}>
              <Leaf size={12} />
              {dietLabel(dish.veg_type)}
            </span>
            {dish.jain_friendly && <span className="badge green">Jain-friendly</span>}
          </div>
        </div>
      </div>
      <p className="small muted allergen-label">
        {dish.allergens.length
          ? 'Catalog allergens: ' + dish.allergens.map(allergenLabel).join(', ')
          : 'No catalog allergens listed'}
      </p>
      <div className="dish-facts">
        <span>
          <Clock3 size={14} /> {dish.eta.minutes} min est.
        </span>
        <span>
          <Flame size={14} /> {dish.spice_level}/5 spice
        </span>
      </div>
      <div className="dish-footer">
        <strong>{money(dish.price)}</strong>
        <button
          className="button secondary"
          disabled={!available || locked}
          aria-label={'Add ' + dish.name + ' to cart'}
          onClick={() => change({ kind: 'add', id: dish.id })}
        >
          <Plus size={15} />
          {confirmed ? 'Add again' : 'Add'}
        </button>
      </div>
      {confirmed && (
        <p className="small success-text" role="status">
          Added to cart.
        </p>
      )}
      {mutation.error && <ErrorNotice>{errorText(mutation.error)}</ErrorNotice>}
    </article>
  )
}
