import { request } from './client'

export const ACTION_STATUSES = ['open', 'in_progress', 'completed', 'verified'] as const
export const ACTION_CATEGORIES = ['signage', 'lighting', 'road_surface', 'junction_review', 'drainage', 'speed_management', 'other'] as const
export const ACTION_PRIORITIES = ['low', 'medium', 'high'] as const
export type ActionStatus = (typeof ACTION_STATUSES)[number]
export type ActionCategory = (typeof ACTION_CATEGORIES)[number]
export type ActionPriority = (typeof ACTION_PRIORITIES)[number]
export type Action = {
  id: number; cell: string; area_label: string; category: ActionCategory; title: string; description: string
  owner: string | null; priority: ActionPriority; due_date: string | null; status: ActionStatus; progress: number
  completion_note: string | null; exception_reason: string | null; reviewer_note: string | null
  risk_index_at_creation: number | null; snapshot_hour_utc: string | null; is_demo: boolean
  created_at: string; updated_at: string
}
/** The only fields the public ledger may carry. Cell ids, descriptions, notes and owners are never part of it. */
export type PublicAction = { id: string; area_label: string; category: ActionCategory; stage: string; progress: number; last_update: string; is_demo: boolean }
export type ActionCreate = Pick<Action, 'cell' | 'area_label' | 'category' | 'title' | 'description' | 'owner' | 'priority' | 'due_date' | 'is_demo'>
export type ActionPatch = Partial<Pick<Action, 'area_label' | 'category' | 'title' | 'description' | 'owner' | 'priority' | 'due_date' | 'progress' | 'status'>> & {
  completion_note?: string; exception_reason?: string; reviewer_note?: string; reopen_reason?: string
}

const record = (value: unknown): Record<string, unknown> => value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {}
const text = (value: unknown) => typeof value === 'string'
const textOrNull = (value: unknown) => value === null || typeof value === 'string'
const oneOf = <T extends string>(list: readonly T[], value: unknown): value is T => typeof value === 'string' && (list as readonly string[]).includes(value)

/** Validates one action row from the API; throws a plain Error naming the field that is wrong. */
export function parseAction(value: unknown): Action {
  const row = record(value)
  const bad = (field: string): never => { throw new Error(`The action response has an invalid ${field}.`) }
  if (typeof row.id !== 'number' || !Number.isInteger(row.id)) bad('id')
  if (!text(row.cell)) bad('cell')
  if (!text(row.title)) bad('title')
  if (!text(row.area_label)) bad('area label')
  if (!oneOf(ACTION_CATEGORIES, row.category)) bad('category')
  if (!oneOf(ACTION_PRIORITIES, row.priority)) bad('priority')
  if (!oneOf(ACTION_STATUSES, row.status)) bad('status')
  if (typeof row.progress !== 'number' || !Number.isFinite(row.progress)) bad('progress')
  for (const field of ['owner', 'due_date', 'completion_note', 'exception_reason', 'reviewer_note', 'snapshot_hour_utc']) if (!textOrNull(row[field] ?? null)) bad(field.replaceAll('_', ' '))
  if (row.risk_index_at_creation != null && typeof row.risk_index_at_creation !== 'number') bad('creation index')
  if (!text(row.created_at) || !text(row.updated_at)) bad('timestamp')
  return {
    id: row.id as number, cell: row.cell as string, area_label: row.area_label as string, category: row.category as ActionCategory,
    title: row.title as string, description: typeof row.description === 'string' ? row.description : '',
    owner: (row.owner ?? null) as string | null, priority: row.priority as ActionPriority, due_date: (row.due_date ?? null) as string | null,
    status: row.status as ActionStatus, progress: row.progress as number,
    completion_note: (row.completion_note ?? null) as string | null, exception_reason: (row.exception_reason ?? null) as string | null,
    reviewer_note: (row.reviewer_note ?? null) as string | null, risk_index_at_creation: (row.risk_index_at_creation ?? null) as number | null,
    snapshot_hour_utc: (row.snapshot_hour_utc ?? null) as string | null, is_demo: row.is_demo === true,
    created_at: row.created_at as string, updated_at: row.updated_at as string,
  }
}

/** Keeps only the seven public fields, whatever else the server sends. */
export function parsePublicAction(value: unknown): PublicAction {
  const row = record(value)
  if (!text(row.id) || !text(row.area_label) || !oneOf(ACTION_CATEGORIES, row.category) || !text(row.stage) || typeof row.progress !== 'number' || !text(row.last_update)) {
    throw new Error('The public ledger response is invalid.')
  }
  return { id: row.id, area_label: row.area_label, category: row.category, stage: row.stage, progress: row.progress, last_update: row.last_update, is_demo: row.is_demo === true }
}

const JSON_HEADERS = { 'Content-Type': 'application/json' }
async function actionBody(path: string, init?: RequestInit, signal?: AbortSignal): Promise<Action> {
  const result = await request(path, null, signal, init)
  if (result.status !== 'ok') throw new Error('Action response was not available.')
  return parseAction(record(result.data).action)
}

export async function listActions(signal?: AbortSignal): Promise<Action[]> {
  const result = await request('/api/actions', null, signal)
  if (result.status !== 'ok') throw new Error('Action response was not available.')
  const rows = record(result.data).actions
  if (!Array.isArray(rows)) throw new Error('The action list response is invalid.')
  return rows.map(parseAction)
}
export const getAction = (id: number, signal?: AbortSignal) => actionBody(`/api/actions/${id}`, undefined, signal)
export const createAction = (data: ActionCreate) => actionBody('/api/actions', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(data) })
export const updateAction = (id: number, patch: ActionPatch) => actionBody(`/api/actions/${id}`, { method: 'PATCH', headers: JSON_HEADERS, body: JSON.stringify(patch) })
export async function listPublicActions(signal?: AbortSignal): Promise<PublicAction[]> {
  const result = await request('/api/public/actions', null, signal)
  if (result.status !== 'ok') throw new Error('The public ledger response was not available.')
  const rows = record(result.data).actions
  if (!Array.isArray(rows)) throw new Error('The public ledger response is invalid.')
  return rows.map(parsePublicAction)
}
