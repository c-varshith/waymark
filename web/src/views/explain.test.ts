import { describe, expect, it } from 'vitest'
import explain from '../api/fixtures/explain.json'
import { parseExplain } from '../api/contracts'
import { contributionWidth, explanationChanged, visibleContributions } from './explain'

describe('explanation presentation', () => {
  const all = parseExplain(explain).contributions
  it('shows the six largest positive and three largest negative values, then all thirteen', () => {
    const compact = visibleContributions(all, false)
    expect(compact).toHaveLength(7)
    expect(compact.filter(item => item.contribution > 0)).toHaveLength(4)
    expect(compact.filter(item => item.contribution < 0)).toHaveLength(3)
    expect(visibleContributions(all, true)).toHaveLength(13)
  })
  it('calculates diverging widths from absolute contribution magnitudes', () => {
    expect(contributionWidth(-2, 4)).toBe(50)
    expect(contributionWidth(9, 4)).toBe(100)
    expect(contributionWidth(1, 0)).toBe(0)
  })
  it('detects changed contribution values by feature name', () => {
    expect(explanationChanged(all, all)).toBe(false)
    expect(explanationChanged(all, all.map(item => item.feature === 'hour_cos' ? { ...item, contribution: item.contribution + 1 } : item))).toBe(true)
  })
})
