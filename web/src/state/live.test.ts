import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import scoresFixture from '../api/fixtures/scores.json'
import careFixture from '../api/fixtures/care_gaps.json'
import metaFixture from '../api/fixtures/snapshot_meta.json'
import wsSnapshot from '../api/fixtures/ws_snapshot.json'
import { request, setDemoRole } from '../api/client'
import { parseCareGaps, parseScores } from '../api/contracts'
import { LiveStore, reconnectDelay } from './live'
class Socket {
  static instances: Socket[] = []
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: (() => void) | null = null
  onerror: (() => void) | null = null
  constructor() { Socket.instances.push(this) }
  close() { this.onclose?.() }
  message(value: unknown) { this.onmessage?.({ data: JSON.stringify(value) }) }
}
const json = (value: unknown, status = 200, headers?: HeadersInit) => new Response(JSON.stringify(value), { status, headers })
const settle = async () => { for (let i = 0; i < 24; i++) await Promise.resolve() }
let store: LiveStore
let fetchMock: ReturnType<typeof vi.fn>
beforeEach(() => {
  vi.useFakeTimers(); Socket.instances = []
  vi.stubGlobal('WebSocket', Socket); vi.stubGlobal('location', { protocol: 'http:', host: '127.0.0.1:5173' })
  vi.stubGlobal('document', { hidden: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })
  fetchMock = vi.fn(async (path: string) => {
    if (path === '/api/changes') return json({}, 404)
    if (path === '/api/snapshot/meta') return json(metaFixture)
    if (path === '/api/scores') return json(scoresFixture, 200, { ETag: '"1"' })
    if (path === '/api/care-gaps') return json(careFixture, 200, { ETag: '"1"' })
    if (path === '/api/actions') return json({ actions: [] })
    throw new Error(`unexpected ${path}`)
  })
  vi.stubGlobal('fetch', fetchMock); store = new LiveStore()
})
afterEach(() => { store.stop(); vi.useRealTimers(); vi.unstubAllGlobals() })
describe('live store', () => {
  it('uses bounded exponential reconnect delays', () => expect([0, 1, 2, 3, 4, 5, 6].map(reconnectDelay)).toEqual([1000, 2000, 4000, 8000, 16000, 30000, 30000]))
  it('falls back to polling on socket loss, avoids unchanged fetches, and restores live', async () => {
    store.start(); await settle(); expect(store.state.changesAvailable).toBe(false)
    Socket.instances[0].close(); await settle()
    expect(store.state.link).toBe('polling'); expect(store.state.live?.rows).toHaveLength(5)
    expect(fetchMock.mock.calls.filter(call => call[0] === '/api/scores')).toHaveLength(1)
    await vi.advanceTimersByTimeAsync(15_000); await settle()
    expect(fetchMock.mock.calls.filter(call => call[0] === '/api/scores')).toHaveLength(1)
    Socket.instances.at(-1)?.message(wsSnapshot); expect(store.state.link).toBe('live'); expect(store.state.live?.rows).toHaveLength(846)
  })
  it('fetches changed snapshots with saved ETags', async () => {
    store.start(); Socket.instances[0].close(); await settle()
    fetchMock.mockImplementation(async (path: string) => {
      if (path === '/api/snapshot/meta') return json({ ...metaFixture, snapshot_id: 2 })
      if (path === '/api/scores') return json({ ...scoresFixture, snapshot_id: 2 })
      if (path === '/api/care-gaps') return json({ ...careFixture, snapshot_id: 2 })
      return json({}, 404)
    })
    await store.poll(); expect(store.state.live?.scores.snapshot_id).toBe(2)
    const sent = fetchMock.mock.calls.filter(call => call[0] === '/api/scores').at(-1)?.[1]
    expect(sent.headers['If-None-Match']).toBe('"1"')
  })
  it('fetches WebSocket summary event ids and throttles live announcements', async () => {
    const event = (id: number) => ({ id, snapshot_id: 2, hour_utc: '2026-12-06T12:00:00Z', kind: 'newly_flagged', cell: `cell-${id}`, risk_before: null, risk_after: 97, delta: null, hospital_name: null, hospital_km: null })
    fetchMock.mockImplementation(async (path: string) => {
      if (path === '/api/changes') return json({ events: [] })
      if (path.startsWith('/api/changes?')) {
        const since = Number(new URLSearchParams(path.split('?')[1]).get('since_id') ?? 0)
        return json({ events: [event(1), event(2), event(3)].filter(row => row.id > since) })
      }
      if (path === '/api/snapshot/meta') return json(metaFixture)
      return json({})
    })
    store.start(); await settle()
    const summary = { flagged_count: 44, flagged_delta: 2, care_gap_count: 4, care_gap_delta: 0, newly_flagged: 2, cleared: 0, event_ids: [1] }
    Socket.instances[0].message({ ...wsSnapshot, changes_summary: summary })
    await settle()
    expect(store.state.changes.map(row => row.id)).toEqual([1])
    expect(store.state.changeAnnouncement).toBe('1 new change')
    Socket.instances[0].message({ ...wsSnapshot, changes_summary: { ...summary, event_ids: [2] } })
    await settle()
    expect(store.state.changes.map(row => row.id)).toEqual([2, 1])
    expect(store.state.changeAnnouncement).toBe('1 new change')
    await vi.advanceTimersByTimeAsync(15_000)
    Socket.instances[0].message({ ...wsSnapshot, changes_summary: { ...summary, event_ids: [3] } })
    await settle()
    expect(store.state.changes.map(row => row.id)).toEqual([3, 2, 1])
    expect(store.state.changeAnnouncement).toBe('1 new change')
  })
  it('updates weather from status without replacing live rows', () => {
    store.start(); Socket.instances[0].message(wsSnapshot)
    Socket.instances[0].message({ schema: 1, type: 'status', state: 'fixture', weather: { source: 'fixture', is_live: false, stale: true, age_seconds: null } })
    expect(store.state.live?.rows).toHaveLength(846); expect(store.state.mode).toBe('fixture'); expect(store.state.stale).toBe(true)
  })
  it('falls back after 40 seconds without a heartbeat', async () => { store.start(); await vi.advanceTimersByTimeAsync(40_000); await settle(); expect(store.state.link).toBe('polling'); expect(fetchMock.mock.calls.some(call => call[0] === '/api/snapshot/meta')).toBe(true) })
  it('keeps the last snapshot and marks it stale when polling fails', async () => {
    store.start(); Socket.instances[0].message(wsSnapshot); fetchMock.mockImplementation(async () => { throw new Error('network unavailable') }); Socket.instances[0].close(); await settle()
    expect(store.state.link).toBe('offline'); expect(store.state.stale).toBe(true); expect(store.state.live?.rows).toHaveLength(846)
  })
  it('keeps replay data independent of live updates', () => {
    store.start(); store.setReplay(parseScores(scoresFixture), parseCareGaps(careFixture)); Socket.instances[0].message(wsSnapshot)
    expect(store.state.replay?.rows).toHaveLength(5); expect(store.state.live?.rows).toHaveLength(846)
  })
  it('pauses polling while hidden', async () => {
    store.start(); Socket.instances[0].close(); await settle(); const count = fetchMock.mock.calls.length
    Object.assign(document, { hidden: true }); await vi.advanceTimersByTimeAsync(15_000); await settle(); expect(fetchMock.mock.calls.length).toBe(count)
  })
})
describe('HTTP client', () => {
  it('sends a returned ETag and accepts 304 without parsing a body', async () => {
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 304 }))
    expect(await request('/api/scores', '"1"')).toEqual({ status: 'not-modified' })
    expect(fetchMock.mock.calls[0][1].headers['If-None-Match']).toBe('"1"')
  })
  it('normalizes string and structured errors', async () => {
    fetchMock.mockResolvedValueOnce(json({ detail: 'Not available' }, 404)).mockResolvedValueOnce(json({ detail: { code: 'bad', message: 'Try again.' } }, 422))
    await expect(request('/api/x')).rejects.toMatchObject({ status: 404, message: 'Not available' })
    await expect(request('/api/x')).rejects.toMatchObject({ status: 422, code: 'bad', message: 'Try again.' })
  })
  it('sends the demo authority header only after the switch is enabled', async () => {
    setDemoRole('authority')
    await request('/api/actions')
    expect(fetchMock.mock.calls.at(-1)?.[1].headers['X-Demo-Role']).toBe('authority')
    setDemoRole('public')
    await request('/api/actions')
    expect(fetchMock.mock.calls.at(-1)?.[1].headers['X-Demo-Role']).toBeUndefined()
  })
})
