const rupees = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
})
const date = new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short' })
export const money = (amount) => rupees.format(amount)
export const dateTime = (iso) => date.format(new Date(iso))
export const statusLabel = (value) =>
  value
    .toLowerCase()
    .replaceAll('_', ' ')
    .replace(/^./, (letter) => letter.toUpperCase())
export function isRecord(value) {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}
