import { expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { CheckoutCard } from '../src/components/checkout/CheckoutCard'
import { preview } from './fixtures'

it('shows the complete authoritative preview and waits for an explicit approval', () => {
  const decide = vi.fn()
  render(<CheckoutCard preview={preview} busy={false} decide={decide} refresh={vi.fn()} />)
  expect(screen.getByText('Mysore Masala Dosa')).toBeVisible()
  expect(screen.getByText('1 × ₹343')).toBeVisible()
  expect(screen.getByText('24 Evaluation Lane, Bengaluru')).toBeVisible()
  expect(screen.getByText(/About 36 min/)).toBeVisible()
  expect(screen.getByText('₹43 over budget')).toBeVisible()
  expect(screen.getByText(/Expires/)).toBeVisible()
  expect(decide).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Continue to second approval' }))
  expect(decide).toHaveBeenCalledExactlyOnceWith('approve')
})

it('suppresses approval on expiry and waits for a request to renew', () => {
  const decide = vi.fn()
  const refresh = vi.fn()
  render(
    <CheckoutCard
      preview={{ ...preview, expires_at: '2024-01-01T00:00:00Z' }}
      decide={decide}
      refresh={refresh}
    />,
  )
  expect(screen.getByText(/This preview expired/)).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Continue to second approval' })).toBeNull()
  expect(decide).not.toHaveBeenCalled()
  expect(refresh).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Get fresh preview' }))
  expect(refresh).toHaveBeenCalledOnce()
})

it('makes the additional-stage action distinct and disables submit while busy', () => {
  const decide = vi.fn()
  render(
    <CheckoutCard
      preview={{ ...preview, approval_id: 'second-stage', stage: 'additional' }}
      busy
      decide={decide}
      refresh={vi.fn()}
    />,
  )
  expect(screen.getByText('Step 2 of 2')).toBeVisible()
  const button = screen.getByRole('button', { name: 'Confirm over-budget or high-value order' })
  expect(button).toBeDisabled()
  fireEvent.click(button)
  expect(decide).not.toHaveBeenCalled()
})
