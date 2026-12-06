import { describe, expect, it } from 'vitest'
import health from './fixtures/health.json'
import cells from './fixtures/cells.json'
import scores from './fixtures/scores.json'
import care from './fixtures/care_gaps.json'
import hospitals from './fixtures/hospitals.json'
import meta from './fixtures/snapshot_meta.json'
import wsSnapshot from './fixtures/ws_snapshot.json'
import wsStatus from './fixtures/ws_status.json'
import wsHeartbeat from './fixtures/ws_heartbeat.json'
import explain from './fixtures/explain.json'
import { parseCareGaps, parseCells, parseChanges, parseChangesSummary, parseExplain, parseHealth, parseHospitals, parseMessage, parseMeta, parseScores } from './contracts'
import { formatHour, formatKm, formatNumber } from '../lib/format'
import { makeHash, parseHash } from '../lib/hash'

describe('saved contracts', () => {
  it('parses health', () => expect(parseHealth(health).weather.source).toBe(health.weather.source))
  it('parses cells', () => expect(parseCells(cells)).toHaveLength(3))
  it('parses score rows under scores', () => expect(parseScores(scores).scores).toHaveLength(5))
  it('parses care rows under cells', () => expect(parseCareGaps(care).cells).toHaveLength(5))
  it('parses hospitals', () => expect(parseHospitals(hospitals)).toHaveLength(28))
  it('parses snapshot metadata', () => expect(parseMeta(meta).snapshot_id).toBe(1))
  it('parses WebSocket snapshot', () => expect(parseMessage(wsSnapshot).type).toBe('snapshot'))
  it('parses the change summary carried by WebSocket snapshots', () => {
    const message = parseMessage(wsSnapshot)
    expect(message.type === 'snapshot' && message.changes_summary).toMatchObject({ flagged_count: 2, care_gap_count: 0, event_ids: [] })
    expect(parseChanges({ events: [] })).toEqual([])
    expect(parseChangesSummary({ flagged_count: 1, flagged_delta: 0, care_gap_count: 0, care_gap_delta: 0, newly_flagged: 0, cleared: 0, event_ids: [] }).event_ids).toEqual([])
  })
  it('parses WebSocket status', () => expect(parseMessage(wsStatus).type).toBe('status'))
  it('parses WebSocket heartbeat', () => expect(parseMessage(wsHeartbeat).type).toBe('heartbeat'))
  it('parses all 13 explanation contributions without exposing margin fields', () => {
    const parsed = parseExplain(explain)
    expect(parsed.contributions).toHaveLength(13)
    expect(parsed.caveat).toContain('not proven causes')
    expect(parsed).not.toHaveProperty('baseline')
    expect(parsed).not.toHaveProperty('raw_score')
  })
  it('rejects an explanation with a missing contribution', () => expect(() => parseExplain({ ...explain, contributions: explain.contributions.slice(1) })).toThrow('expected 13 unique features'))
  it('rejects changed row keys', () => { expect(() => parseScores({ ...scores, scores: undefined, rows: scores.scores })).toThrow('scores'); expect(() => parseCareGaps({ ...care, cells: undefined })).toThrow('cells'); expect(() => parseHospitals({ hospitals: null })).toThrow('hospitals') })
})
describe('formatting and links', () => {
  it('keeps missing values distinct from zero', () => { expect(formatNumber(null)).toBe('—'); expect(formatKm(null)).toBe('—'); expect(formatNumber(0)).toBe('0.0'); expect(formatKm(0)).toBe('0.0 km'); expect(formatHour(null)).toBe('—') })
  it('shows Houston time and UTC', () => { expect(formatHour('2026-12-05T19:00:00Z')).toContain('1:00 PM Houston'); expect(formatHour('2026-12-05T19:00:00Z')).toContain('7:00 PM UTC') })
  it('round trips the selected view, cell and replay hour', () => expect(parseHash(makeHash({ view: 'care', cell: '89446c06923ffff', at: '2026-12-04T14:00:00+00:00' }))).toEqual({ view: 'care', cell: '89446c06923ffff', at: '2026-12-04T14:00:00+00:00' }))
})
describe('optional backend fields', () => {
  it('accepts snapshots without the B1 change summary and without next_score_utc', () => { expect(parseMeta(meta).next_score_utc).toBeNull(); expect(parseScores(scores).threshold).toBe(95) })
  it('reads D75 and threshold from the care contract', () => { const c = parseCareGaps(care); expect(c.d75_km).toBeCloseTo(3.563, 3); expect(c.threshold).toBe(95) })
  it('reads next_score_utc when B1 adds it', () => expect(parseMeta({ ...meta, next_score_utc: '2026-12-05T20:00:00+00:00' }).next_score_utc).toBe('2026-12-05T20:00:00+00:00'))
})
