import { describe, expect, it } from 'vitest'
import { mergeChanges } from './changes'
import { visibleChanges } from './changeView'
import type { ChangeEvent } from '../api/contracts'

const event = (id: number, kind: ChangeEvent['kind'] = 'riser'): ChangeEvent => ({ id, snapshot_id: id, hour_utc: '2026-12-06T12:00:00Z', kind, cell: `cell-${id}`, risk_before: 1, risk_after: 4, delta: 3, hospital_name: null, hospital_km: null })

describe('change feed merge', () => {
  it('deduplicates ids and orders newest first', () => {
    const result = mergeChanges([event(3), event(1)], [event(2), event(3)])
    expect(result.events.map(row => row.id)).toEqual([3, 2, 1])
    expect(result.added.map(row => row.id)).toEqual([2])
  })
  it('keeps the bounded history newest-first', () => {
    expect(mergeChanges([], [event(1), event(3), event(2)], 2).events.map(row => row.id)).toEqual([3, 2])
  })
  it('filters flag and care-gap events while retaining risers in All', () => {
    const flagged = event(1, 'newly_flagged')
    const gap = event(2, 'care_gap_opened')
    const riser = event(3, 'riser')
    expect(visibleChanges([riser, gap, flagged], 'all')).toEqual([riser, gap, flagged])
    expect(visibleChanges([riser, gap, flagged], 'flags')).toEqual([flagged])
    expect(visibleChanges([riser, gap, flagged], 'care')).toEqual([gap])
  })
})
