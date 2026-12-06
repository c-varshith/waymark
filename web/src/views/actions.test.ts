import { describe, expect, it } from 'vitest'
import type { Action, PublicAction } from '../api/actions'
import { parsePublicAction } from '../api/actions'
import { buildTransition, filterActions, isOverdue, nextStatuses, publicLedgerRows, suggestAreaLabel } from './actions'

const row = (overrides: Partial<Action> = {}): Action => ({
  id: 12, cell: '89446c06923ffff', area_label: 'Near General Hospital', category: 'lighting', title: 'Inspect streetlights', description: 'Internal detail',
  owner: 'Private owner', priority: 'high', due_date: null, status: 'open', progress: 0, completion_note: null, exception_reason: null,
  reviewer_note: null, risk_index_at_creation: 97, snapshot_hour_utc: '2026-12-06T12:00:00Z', is_demo: false,
  created_at: '2026-12-06T12:00:00Z', updated_at: '2026-12-06T12:00:00Z', ...overrides,
})

describe('F9 action helpers', () => {
  it('filters actions by stage, priority, category, and searchable text', () => {
    const actions = [row(), row({ id: 13, status: 'in_progress', category: 'junction_review', title: 'Review crossing', priority: 'medium' })]
    expect(filterActions(actions, { status: 'open', priority: 'high', category: 'lighting', search: 'near general' }).map(item => item.id)).toEqual([12])
    expect(filterActions(actions, { status: 'all', priority: 'all', category: 'all', search: 'WM-0013' }).map(item => item.id)).toEqual([13])
  })
  it('uses only backend-supported status transitions and required notes', () => {
    expect(nextStatuses('open')).toEqual(['in_progress'])
    expect(buildTransition('in_progress', 'completed', { completion_note: '', exception_reason: '', reviewer_note: '', reopen_reason: '' })).toMatchObject({ ok: false })
    expect(buildTransition('in_progress', 'completed', { completion_note: '', exception_reason: 'Closed for repair', reviewer_note: '', reopen_reason: '' })).toEqual({ ok: true, patch: { status: 'completed', exception_reason: 'Closed for repair' } })
    expect(buildTransition('completed', 'verified', { completion_note: '', exception_reason: '', reviewer_note: 'Checked', reopen_reason: '' })).toEqual({ ok: true, patch: { status: 'verified', reviewer_note: 'Checked' } })
    expect(buildTransition('verified', 'in_progress', { completion_note: '', exception_reason: '', reviewer_note: '', reopen_reason: 'Work remains' })).toEqual({ ok: true, patch: { status: 'in_progress', reopen_reason: 'Work remains' } })
  })
  it('projects only the seven public fields even if private fields arrive', () => {
    const parsed = parsePublicAction({ id: 'WM-0012', area_label: 'Near General Hospital', category: 'lighting', stage: 'Open', progress: 0, last_update: '2026-12-06', is_demo: true, cell: '89446c06923ffff', description: 'private', owner: 'private' })
    const projected = publicLedgerRows([parsed])[0]
    expect(Object.keys(projected).sort()).toEqual(['area_label', 'category', 'id', 'is_demo', 'last_update', 'progress', 'stage'])
    expect(JSON.stringify(projected)).not.toMatch(/cell|description|owner/)
  })
  it('suggests an area from the nearest listed hospital and handles unavailable names', () => {
    expect(suggestAreaLabel({ care: { hospital_name: 'Memorial Hospital' } } as never)).toBe('Near Memorial Hospital')
    expect(suggestAreaLabel(null)).toBe('Houston planning area')
  })
  it('marks due dates overdue by local calendar date except verified actions', () => {
    expect(isOverdue({ due_date: '2026-12-05', status: 'open' }, new Date(2026, 11, 6))).toBe(true)
    expect(isOverdue({ due_date: '2026-12-05', status: 'verified' }, new Date(2026, 11, 6))).toBe(false)
  })
  it('keeps public rows aligned with the saved contract type', () => {
    const item: PublicAction = { id: 'WM-0012', area_label: 'North', category: 'lighting', stage: 'Open', progress: 0, last_update: '2026-12-06', is_demo: false }
    expect(publicLedgerRows([item])).toEqual([item])
  })
})
