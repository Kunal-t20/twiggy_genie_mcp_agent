import { isRecord } from './format'
export class ApiError extends Error {
  status
  code
  constructor(message, status, code) {
    super(message)
    this.status = status
    this.code = code
    this.name = 'ApiError'
  }
}
export function apiError(status, body, authenticated) {
  const detail = isRecord(body) ? body.detail : null
  if (status === 401) {
    return new ApiError(
      authenticated ? 'Your session has expired. Sign in to continue.' : 'Email or password is incorrect.',
      status,
    )
  }
  if (status >= 500) return new ApiError('Twiggy is temporarily unavailable. Try again in a moment.', status)
  if (isRecord(detail) && typeof detail.message === 'string') {
    return new ApiError(detail.message, status, typeof detail.code === 'string' ? detail.code : undefined)
  }
  if (status === 409 && typeof detail === 'string') return new ApiError(detail, status)
  if (status === 422)
    return new ApiError('Check the highlighted fields or submitted values and try again.', status)
  if (status === 404) return new ApiError('This item or conversation could not be found.', status)
  return new ApiError('Twiggy could not complete this request.', status)
}
export function errorText(error) {
  return error instanceof ApiError ? error.message : 'The connection was interrupted. Please try again.'
}
