import { describe, expect, it } from 'vitest'
import { modeChip } from './status'
import { plainError, ApiError } from '../api/client'
import { formatAge, formatCountdown, formatInt, hourParts, relativeTime, shortCell } from './format'

const w = (is_live: boolean) => ({ source: 's', is_live, stale: false, age_seconds: 0 })
describe('mode chip rules', () => {
  it('live with live weather is LIVE', () => expect(modeChip('live', w(true))).toEqual({ kind: 'live', label: 'LIVE' }))
  it('live with replay weather is REPLAY WEATHER', () => expect(modeChip('live', w(false))).toEqual({ kind: 'replay', label: 'REPLAY WEATHER' }))
  it('scenario and fixture', () => { expect(modeChip('scenario', null).label).toBe('SCENARIO'); expect(modeChip('fixture', w(false)).label).toBe('FIXTURE') })
  it('no mode yet', () => expect(modeChip(null, null).kind).toBe('neutral'))
})
describe('plain errors', () => {
  it('turns both backend shapes into one sentence', () => {
    expect(plainError(new ApiError(422, 'hour_not_available', 'That hour is not available'))).toBe('That hour is not available.')
    expect(plainError(new ApiError(404, null, 'x'))).toBe('That item was not found.')
    expect(plainError(new ApiError(502, null, 'Bad Gateway'))).toBe('The WAYMARK server is not responding.')
    expect(plainError(new TypeError('Failed to fetch'))).toBe('The WAYMARK server cannot be reached.')
  })
})
describe('formatters', () => {
  it('shows dashes for missing values and keeps zero', () => { expect(formatInt(null)).toBe('—'); expect(formatInt(0)).toBe('0'); expect(formatAge(null)).toBe('—'); expect(formatAge(0)).toBe('0 s') })
  it('formats ages', () => { expect(formatAge(45)).toBe('45 s'); expect(formatAge(600)).toBe('10 min') })
  it('countdown', () => { const now = Date.parse('2026-12-06T10:00:00Z'); expect(formatCountdown('2026-12-06T10:01:05Z', now)).toBe('1:05'); expect(formatCountdown('2026-12-06T09:59:00Z', now)).toBe('due'); expect(formatCountdown(null, now)).toBe('—') })
  it('Houston time with UTC beside it', () => expect(hourParts('2026-12-05T19:00:00Z')).toEqual({ local: '1:00 PM', utc: '19:00 UTC' }))
  it('relative time and distinguishable short ids', () => { expect(relativeTime('2026-12-06T10:00:00Z', Date.parse('2026-12-06T10:02:00Z'))).toBe('2 min ago'); expect(shortCell('89446c06923ffff')).toBe('89446c06923…fff'); expect(shortCell('89446c06927ffff')).not.toBe(shortCell('89446c06923ffff')) })
})
