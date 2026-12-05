import { describe, expect, it } from 'vitest'
import { diffPaint, paintOf, riskClass, summarize, topCells, rankOf } from './risk'
import type { JoinedRow } from '../state/live'
import { cellGeo, allBounds } from './geo'

const row = (cell: string, risk_index: number | null, flagged: boolean | null = false, gap: boolean | null = false): JoinedRow => ({ cell, risk_index, flagged, care: { cell, risk_index, flagged, hospital_km: 1, hospital_id: 'h', hospital_name: 'H', hospital_emergency: 'yes', care_gap: gap, priority: 0 } })

describe('risk classes', () => {
  it('uses the five bands from the plan', () => {
    expect([0, 19.99, 20, 39.9, 40, 60, 80, 100].map(v => riskClass(v)?.id)).toEqual([1, 1, 2, 2, 3, 4, 5, 5])
  })
  it('never turns missing data into a class', () => { expect(riskClass(null)).toBeNull(); expect(riskClass(NaN)).toBeNull() })
})
describe('paint diff', () => {
  it('marks null as -1 (no data), not 0', () => { expect(paintOf(row('a', null, null)).risk).toBe(-1); expect(paintOf(row('a', 0)).risk).toBe(0) })
  it('only returns cells whose paint changed', () => {
    const first = diffPaint(new Map(), [row('a', 10), row('b', 50), row('c', null, null)])
    expect(first.changed).toHaveLength(3)
    const second = diffPaint(first.next, [row('a', 10), row('b', 55), row('c', null, null)])
    expect(second.changed.map(([id]) => id)).toEqual(['b'])
    const third = diffPaint(second.next, [row('a', 10, true), row('b', 55, false, true), row('c', null, null)])
    expect(third.changed.map(([id]) => id)).toEqual(['a', 'b'])
  })
})
describe('summaries', () => {
  const rows = [row('a', 96, true), row('b', 40), row('c', null, null, null), row('d', 70, false, true)]
  it('counts flagged, gaps and no data', () => expect(summarize(rows)).toEqual({ total: 4, flagged: 1, noData: 1, gaps: 1 }))
  it('orders top cells by index and skips no data', () => expect(topCells(rows, 3).map(r => r.cell)).toEqual(['a', 'd', 'b']))
  it('ranks 1 as the highest index', () => { expect(rankOf(rows, 'a')).toBe(1); expect(rankOf(rows, 'c')).toBeNull() })
})
describe('geometry', () => {
  const features = [{ properties: { cell: 'x' }, geometry: { type: 'Polygon', coordinates: [[[-95.4, 29.7], [-95.3, 29.7], [-95.3, 29.8], [-95.4, 29.7]]] } }, { properties: {}, geometry: {} }]
  it('finds centres and bounds, skipping features without a cell id', () => {
    const g = cellGeo(features); expect(g.size).toBe(1)
    expect(g.get('x')?.center[0]).toBeCloseTo(-95.35); expect(allBounds(g)).toEqual([-95.4, 29.7, -95.3, 29.8])
  })
})
