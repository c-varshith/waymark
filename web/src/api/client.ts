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

/** FastAPI validation errors arrive as a list of {loc, msg}; show the first one as "Field: reason". */
function validationMessage(items: unknown[]): string | null {
  const first = items[0]
  if (!first || typeof first !== 'object') return null
  const { loc, msg } = first as { loc?: unknown; msg?: unknown }
  if (typeof msg !== 'string' || !msg) return null
  const field = Array.isArray(loc) && loc.length ? String(loc[loc.length - 1]).replaceAll('_', ' ') : ''
  const label = field ? field.charAt(0).toUpperCase() + field.slice(1) : ''
  return label ? `${label}: ${msg}` : msg
}

/** Sentences for backend error codes, so a raw code such as authority_role_required never reaches the screen. */
const CODE_TEXT: Record<string, string> = {
  authority_role_required: 'Switch the demo role to Authority to do this.',
  illegal_transition: 'That stage change is not allowed from the current stage.',
  note_required: 'A note is required for this change.',
  action_not_found: 'That action was not found.',
}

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
    const record = detail && typeof detail === 'object' && !Array.isArray(detail) ? detail as Record<string, unknown> : null
    const code = typeof record?.code === 'string' ? record.code : typeof detail === 'string' && /^[a-z_]+$/.test(detail) ? detail : null
    const message = typeof detail === 'string' ? detail : Array.isArray(detail) ? validationMessage(detail) ?? `The server answered ${response.status}.` : typeof record?.message === 'string' ? record.message : `The server answered ${response.status}.`
    throw new ApiError(response.status, code, message)
  }
  return { status: 'ok', data: await response.json(), etag: response.headers.get('ETag') }
}

/** Plain-sentence text for any thrown value, for banners and error states. */
export function plainError(error: unknown): string {
  if (error instanceof ApiError && [502, 503, 504].includes(error.status)) return 'The WAYMARK server is not responding.'
  if (error instanceof ApiError && error.code && CODE_TEXT[error.code]) return CODE_TEXT[error.code]
  if (error instanceof ApiError && /^[a-z]+(_[a-z]+)+$/.test(error.message)) { const words = error.message.replaceAll('_', ' '); return `${words.charAt(0).toUpperCase()}${words.slice(1)}.` }
  if (error instanceof ApiError) return error.status === 404 ? 'That item was not found.' : error.message.endsWith('.') ? error.message : `${error.message}.`
  if (error instanceof DOMException && error.name === 'AbortError') return 'The request was cancelled.'
  if (error instanceof TypeError) return 'The WAYMARK server cannot be reached.'
  return error instanceof Error && error.message ? (error.message.endsWith('.') ? error.message : `${error.message}.`) : 'Something went wrong.'
}
