export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export async function apiFetch(
  input: RequestInfo | URL,
  init?: RequestInit,
): Promise<Response> {
  let response: Response
  try {
    response = await fetch(input, {
      ...init,
      credentials: 'same-origin',
    })
  } catch {
    throw new ApiError('Server non raggiungibile.', 0)
  }

  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null)
    const detail =
      typeof body === 'object' && body !== null && 'detail' in body
        ? body.detail
        : undefined
    throw new ApiError(
      typeof detail === 'string' ? detail : 'Richiesta non riuscita.',
      response.status,
    )
  }

  return response
}
