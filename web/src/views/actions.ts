import { ACTION_STATUSES } from '../api/actions'
import type { Action, ActionPatch, ActionStatus, PublicAction } from '../api/actions'
import type { JoinedRow } from '../state/live'

export const STATUS_LABEL: Record<ActionStatus, string> = { open: 'Open', in_progress: 'In progress', completed: 'Completed', verified: 'Verified' }
export const STATUS_ORDER: readonly ActionStatus[] = ACTION_STATUSES

/** Limits shown beside each field. Title, area label and description match the saved contract; owner is kept short. */
export const LIMITS = { title: 80, area_label: 120, description: 500, owner: 80, note: 500 } as const

/** "road_surface" becomes "Road surface" everywhere it is shown. */
export function humanize(value: string): string {
  const words = value.replaceAll('_', ' ').trim()
  return words.charAt(0).toUpperCase() + words.slice(1)
}
/** Same reference the public ledger uses, so a row can be matched across both views. */
export const actionRef = (id: number) => `WM-${String(id).padStart(4, '0')}`

export type ActionFilters = { status: string; priority: string; category: string; search: string }
export const NO_FILTERS: ActionFilters = { status: 'all', priority: 'all', category: 'all', search: '' }
export const filtersActive = (filters: ActionFilters) => filters.status !== 'all' || filters.priority !== 'all' || filters.category !== 'all' || filters.search.trim() !== ''

export function filterActions(actions: Action[], filters: ActionFilters): Action[] {
  const query = filters.search.trim().toLocaleLowerCase()
  return actions.filter(action => (filters.status === 'all' || action.status === filters.status)
    && (filters.priority === 'all' || action.priority === filters.priority)
    && (filters.category === 'all' || action.category === filters.category)
    && (!query || [action.title, action.area_label, action.cell, action.category, action.category.replaceAll('_', ' '), action.owner ?? '', actionRef(action.id)].some(value => value.toLocaleLowerCase().includes(query))))
}
/** Newest first, so a freshly created action is at the top and rows do not jump when one is updated. */
export const sortActions = (actions: Action[]): Action[] => [...actions].sort((a, b) => b.id - a.id)

export function nextStatuses(status: ActionStatus): ActionStatus[] {
  return ({ open: ['in_progress'], in_progress: ['completed'], completed: ['verified', 'in_progress'], verified: ['in_progress'] } as Record<ActionStatus, ActionStatus[]>)[status]
}

export type TransitionInput = { completion_note: string; exception_reason: string; reviewer_note: string; reopen_reason: string }
export const EMPTY_TRANSITION: TransitionInput = { completion_note: '', exception_reason: '', reviewer_note: '', reopen_reason: '' }
export type TransitionResult = { ok: true; patch: ActionPatch } | { ok: false; message: string }

/**
 * The PATCH body for one stage change, with the same note rules the backend enforces:
 * completing needs a completion note or an exception reason, verifying needs a reviewer note,
 * and leaving Completed or Verified needs a reopen reason. Each note comes from its own field.
 */
export function buildTransition(from: ActionStatus, to: ActionStatus, input: TransitionInput): TransitionResult {
  if (!nextStatuses(from).includes(to)) return { ok: false, message: 'That stage change is not allowed from the current stage.' }
  const completion = input.completion_note.trim(), exception = input.exception_reason.trim(), reviewer = input.reviewer_note.trim(), reopen = input.reopen_reason.trim()
  if (to === 'completed') {
    if (!completion && !exception) return { ok: false, message: 'Enter a completion note or an exception reason.' }
    return { ok: true, patch: { status: to, ...(completion ? { completion_note: completion } : {}), ...(exception ? { exception_reason: exception } : {}) } }
  }
  if (to === 'verified') return reviewer ? { ok: true, patch: { status: to, reviewer_note: reviewer } } : { ok: false, message: 'Enter a reviewer note to verify this action.' }
  if (from === 'completed' || from === 'verified') return reopen ? { ok: true, patch: { status: to, reopen_reason: reopen } } : { ok: false, message: 'Enter a reason for reopening this action.' }
  return { ok: true, patch: { status: to } }
}
/** Sentence shown beside the stage form when the server answers note_required. */
export function noteRequiredMessage(to: ActionStatus, from: ActionStatus): string {
  if (to === 'completed') return 'The server needs a completion note or an exception reason.'
  if (to === 'verified') return 'The server needs a reviewer note to verify this action.'
  return from === 'open' ? 'The server needs a note for this change.' : 'The server needs a reason for reopening this action.'
}

export function publicLedgerRows(rows: PublicAction[]) {
  return rows.map(({ id, area_label, category, stage, progress, last_update, is_demo }) => ({ id, area_label, category, stage, progress, last_update, is_demo }))
}

/** Suggested public area label for the create form. Always editable; it appears on the public ledger. */
export function suggestAreaLabel(row: Pick<JoinedRow, 'care'> | null): string {
  const hospital = row?.care?.hospital_name?.trim()
  return hospital ? `Near ${hospital}` : 'Houston planning area'
}

/** True when a due date (YYYY-MM-DD) is before today and the action is not yet verified. */
export function isOverdue(action: Pick<Action, 'due_date' | 'status'>, today = new Date()): boolean {
  if (!action.due_date || action.status === 'verified') return false
  const local = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`
  return action.due_date < local
}

export function areaLabelInvalid(label: string): boolean {
  return /[0-9a-f]{15}/i.test(label) || /(?<![\d.])[+-]?\d{1,3}(?:\.\d+)?(?:\s*[,;/]\s*|\s+)[+-]?\d{1,3}(?:\.\d+)?(?![\d.])/.test(label)
}
