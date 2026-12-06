import { describe, expect, it } from 'vitest'
import { careDistancePercent, rankCareRows } from './care'
import type { JoinedRow } from '../state/live'

const row = (cell: string, priority: number | null, extra: Partial<NonNullable<JoinedRow['care']>> = {}): JoinedRow => ({
  cell, risk_index: extra.risk_index === undefined ? 70 : extra.risk_index, flagged: true,
  care: { cell, risk_index: 70, flagged: true, hospital_km: 4, hospital_id: 'h1', hospital_name: 'Hospital', hospital_emergency: 'yes', care_gap: true, priority, ...extra },
})

describe('care planner ranking', () => {
  it('positions the D75 mark and cell distance on the same 5.3 km scale', () => {
    expect(careDistancePercent(3.563)).toBeCloseTo(67.23, 1)
    expect(careDistancePercent(5.3)).toBe(100)
    expect(careDistancePercent(null)).toBeNull()
  })
  it('sorts priority descending with deterministic cell ties and nulls last', () => {
    expect(rankCareRows([row('b', 0.8), row('a', 0.8), row('c', null)], { gapsOnly: false, emergencyOnly: false, minimumIndex: null }).map(r => r.cell)).toEqual(['a', 'b', 'c'])
  })
  it('filters on care gap, emergency tag and minimum index without converting nulls to zero', () => {
    const rows = [row('gap', 0.9), row('not-gap', 0.8, { care_gap: false }), row('no-index', 0.7, { risk_index: null })]
    expect(rankCareRows(rows, { gapsOnly: true, emergencyOnly: true, minimumIndex: 60 }).map(r => r.cell)).toEqual(['gap'])
    expect(rankCareRows(rows, { gapsOnly: false, emergencyOnly: false, minimumIndex: 0 }).map(r => r.cell)).toEqual(['gap', 'not-gap'])
  })
})
