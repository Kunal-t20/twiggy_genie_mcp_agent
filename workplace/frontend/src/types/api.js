export const diets = {
  veg: 'Vegetarian',
  jain: 'Jain',
  eggetarian: 'Eggetarian',
  nonveg: 'Nonvegetarian',
}
export const cities = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
export const cuisines = [
  'South Indian',
  'North Indian',
  'Chinese',
  'Seafood',
  'Biryani',
  'Desserts',
  'Healthy',
  'Fast Food',
]
export const allergens = {
  dairy: 'Dairy',
  egg: 'Egg',
  gluten: 'Gluten',
  peanut: 'Peanut',
  shellfish: 'Shellfish',
  soy: 'Soy',
  tree_nut: 'Tree nut',
}
export const orderStatuses = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED']
export const dietLabel = (value) => diets[value] ?? value
export const allergenLabel = (value) => allergens[value] ?? value
