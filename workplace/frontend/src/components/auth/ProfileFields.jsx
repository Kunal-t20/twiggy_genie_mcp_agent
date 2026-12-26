import { allergenLabel, allergens, cities, diets } from '../../types/api'
import { ApiError } from '../../utils/errors'
export function profileInput(event) {
  const data = new FormData(event.currentTarget)
  const numberOrNull = (name) => (data.get(name) ? Number(data.get(name)) : null)
  const name = String(data.get('name') ?? '').trim()
  const address = String(data.get('delivery_address') ?? '').trim()
  if (!name || !address) throw new ApiError('Enter your name and delivery address.', 422)
  return {
    name,
    delivery_address: address,
    city: data.get('city'),
    diet: data.get('diet'),
    allergens: data.getAll('allergens'),
    default_budget: Number(data.get('default_budget')),
    latitude: numberOrNull('latitude'),
    longitude: numberOrNull('longitude'),
  }
}
export function ProfileFields({ profile, coordinates = true }) {
  return (
    <>
      <label>
        Full name
        <input
          name="name"
          autoComplete="name"
          placeholder="Your name"
          defaultValue={profile?.name}
          required
          maxLength={100}
        />
      </label>
      <label>
        Delivery address
        <input
          name="delivery_address"
          autoComplete="street-address"
          placeholder="Street address and area"
          defaultValue={profile?.delivery_address}
          required
          maxLength={300}
        />
      </label>
      <div className="form-grid">
        <label>
          City
          <select name="city" defaultValue={profile?.city ?? 'Bengaluru'}>
            {cities.map((city) => (
              <option key={city}>{city}</option>
            ))}
          </select>
        </label>
        <label>
          Dietary preference
          <select name="diet" defaultValue={profile?.diet ?? 'veg'}>
            {Object.entries(diets).map(([key, label]) => (
              <option value={key} key={key}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <label>
        Default budget (₹)
        <input
          name="default_budget"
          type="number"
          min={1}
          max={2147483647}
          step={1}
          required
          defaultValue={profile?.default_budget ?? 500}
        />
      </label>
      <fieldset className="allergen-field">
        <legend>Exclude allergens</legend>
        <div className="checkbox-grid">
          {Object.keys(allergens).map((key) => (
            <label className="checkbox-chip" key={key}>
              <input
                type="checkbox"
                name="allergens"
                value={key}
                defaultChecked={profile?.allergens.includes(key)}
              />
              {allergenLabel(key)}
            </label>
          ))}
        </div>
        <p className="muted small">Based on catalog labels. Kitchen cross-contact is unknown.</p>
      </fieldset>
      {coordinates && (
        <div className="form-grid">
          <label>
            Latitude <span className="muted">(optional)</span>
            <input
              type="number"
              name="latitude"
              min={-90}
              max={90}
              step="any"
              defaultValue={profile?.latitude ?? ''}
            />
          </label>
          <label>
            Longitude <span className="muted">(optional)</span>
            <input
              type="number"
              name="longitude"
              min={-180}
              max={180}
              step="any"
              defaultValue={profile?.longitude ?? ''}
            />
          </label>
          <p className="muted small form-span">
            Delivery estimates use your city centre when either coordinate is blank.
          </p>
        </div>
      )}
    </>
  )
}
