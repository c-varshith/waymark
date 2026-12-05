export class ApiError extends Error {
  code: string | null
  status: number
  constructor(status: number, code: string | null, message: string) { super(message); this.status = status; this.code = code }
}
export type DemoRole = 'public' | 'authority'
let demoRole: DemoRole = 'public'
export function setDemoRole(role: DemoRole) { demoRole = role }
export function getDemoRole(): DemoRole { return demoRole }
export type ApiResult = { status: 'ok'; data: unknown; etag: string | null } | { status: 'not-modified' }

/** One request wrapper. Both backend error shapes (plain string detail, or {code, message}) become one ApiError. */
export async function request(path: string, etag?: string | null, signal?: AbortSignal, init?: RequestInit): Promise<ApiResult> {
  const headers: Record<string, string> = { ...(init?.headers as Record<string, string> | undefined) }
  if (demoRole === 'authority') headers['X-Demo-Role'] = 'authority'
  else delete headers['X-Demo-Role']
  if (etag) headers['If-None-Match'] = etag
  const response = await fetch(path, { ...init, headers, signal })
  if (response.status === 304) return { status: 'not-modified' }
  if (!response.ok) {
    let body: unknown
    try { body = await response.json() } catch { body = null }
    const detail = body && typeof body === 'object' && 'detail' in body ? (body as { detail: unknown }).detail : body
    const record = detail && typeof detail === 'object' ? detail as Record<string, unknown> : null
    const code = typeof record?.code === 'string' ? record.code : typeof detail === 'string' && /^[a-z_]+$/.test(detail) ? detail : null
    const message = typeof detail === 'string' ? detail : typeof record?.message === 'string' ? record.message : `The server answered ${response.status}.`
    throw new ApiError(response.status, code, message)
  }
  return { status: 'ok', data: await response.json(), etag: response.headers.get('ETag') }
}

/** Plain-sentence text for any thrown value, for banners and error states. */
export function plainError(error: unknown): string {
  if (error instanceof ApiError && [502, 503, 504].includes(error.status)) return 'The WAYMARK server is not responding.'
  if (error instanceof ApiError) return error.status === 404 ? 'That item was not found.' : error.message.endsWith('.') ? error.message : `${error.message}.`
  if (error instanceof DOMException && error.name === 'AbortError') return 'The request was cancelled.'
  if (error instanceof TypeError) return 'The WAYMARK server cannot be reached.'
  return error instanceof Error && error.message ? (error.message.endsWith('.') ? error.message : `${error.message}.`) : 'Something went wrong.'
}
