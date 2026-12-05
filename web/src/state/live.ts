import { ApiError, request } from '../api/client'
import { parseCareGaps, parseMessage, parseMeta, parseScores } from '../api/contracts'
import type { CareGaps, Meta, ScoreRow, Scores, Weather } from '../api/contracts'

export type Link = 'connecting' | 'live' | 'polling' | 'offline'
export type JoinedRow = ScoreRow & { care: CareGaps['cells'][number] | null }
export type Snapshot = { scores: Scores; care: CareGaps; rows: JoinedRow[] }
export type LiveState = { link: Link; mode: string | null; weather: Weather | null; meta: Meta | null; live: Snapshot | null; replay: Snapshot | null; stale: boolean; error: string | null; changes: unknown[]; changesAvailable: boolean | null }
export const reconnectDelay = (attempt: number) => Math.min(30_000, 1000 * 2 ** Math.min(attempt, 5))
export function joinSnapshot(scores: Scores, care: CareGaps): Snapshot {
  const byCell = new Map(care.cells.map(row => [row.cell, row]))
  return { scores, care, rows: scores.scores.map(row => ({ ...row, care: byCell.get(row.cell) ?? null })) }
}
export class LiveStore {
  state: LiveState = { link: 'connecting', mode: null, weather: null, meta: null, live: null, replay: null, stale: false, error: null, changes: [], changesAvailable: null }
  private listeners = new Set<() => void>()
  private socket: WebSocket | null = null
  private retry: ReturnType<typeof setTimeout> | null = null
  private monitor: ReturnType<typeof setInterval> | null = null
  private pollTimer: ReturnType<typeof setInterval> | null = null
  private attempt = 0
  private lastHeartbeatAt = 0
  private started = false
  private polling = false
  private epoch = 0
  private abort: AbortController | null = null
  private tags: { scores: string | null; care: string | null } = { scores: null, care: null }
  subscribe = (listener: () => void) => { this.listeners.add(listener); return () => { this.listeners.delete(listener) } }
  getSnapshot = () => this.state
  private update(value: Partial<LiveState>) { this.state = { ...this.state, ...value }; this.listeners.forEach(listener => listener()) }
  start() {
    if (this.started) return
    this.started = true; this.epoch++; this.abort = new AbortController(); this.lastHeartbeatAt = Date.now()
    document.addEventListener('visibilitychange', this.onVisibility)
    this.connect(); this.monitor = setInterval(() => { if (Date.now() - this.lastHeartbeatAt >= 40_000 && this.state.link !== 'offline') this.fallback() }, 1000)
    void this.loadChanges()
  }
  stop() {
    this.started = false; this.epoch++; this.abort?.abort(); this.abort = null; document.removeEventListener('visibilitychange', this.onVisibility)
    if (this.retry) clearTimeout(this.retry); if (this.monitor) clearInterval(this.monitor); if (this.pollTimer) clearInterval(this.pollTimer)
    this.retry = null; this.monitor = null; this.pollTimer = null; this.polling = false
    const socket = this.socket; this.socket = null; socket?.close()
  }
  setReplay(scores: Scores, care: CareGaps) { this.update({ replay: joinSnapshot(scores, care) }) }
  clearReplay() { this.update({ replay: null }) }
  private onVisibility = () => { if (!document.hidden && (this.state.link === 'polling' || this.state.link === 'offline')) void this.poll() }
  private connect() {
    if (!this.started || this.socket) return
    const scheme = location.protocol === 'https:' ? 'wss:' : 'ws:'
    let ws: WebSocket
    try { ws = new WebSocket(`${scheme}//${location.host}/ws/risk`) } catch { this.fallback(); this.scheduleReconnect(); return }
    this.socket = ws
    this.lastHeartbeatAt = Date.now()
    ws.onmessage = event => {
      if (!this.started || this.socket !== ws) return
      try {
        const msg = parseMessage(JSON.parse(String(event.data)))
        if (msg.type === 'heartbeat') this.lastHeartbeatAt = Date.now()
        this.attempt = 0
        if (this.pollTimer) clearInterval(this.pollTimer); this.pollTimer = null
        if (msg.type === 'snapshot') {
          if (msg.scores.snapshot_id !== msg.snapshot_id || msg.care_gaps.snapshot_id !== msg.snapshot_id) throw new Error('Snapshot identifiers do not match.')
          this.update({ link: 'live', live: joinSnapshot(msg.scores, msg.care_gaps), mode: msg.scores.mode, weather: msg.scores.weather, stale: msg.scores.weather.stale === true, error: null })
          void this.refreshMeta(msg.snapshot_id)
        } else if (msg.type === 'status') this.update({ link: 'live', mode: msg.state === 'fixture' ? 'fixture' : this.state.mode, weather: msg.weather, stale: msg.state === 'degraded' || msg.weather.stale === true, error: msg.state === 'degraded' ? 'The data feed is degraded.' : null })
        else this.update({ link: 'live', error: null })
      } catch (error) { this.update({ error: error instanceof Error ? error.message : 'Invalid live update.', stale: true }); this.fallback(); ws.close() }
    }
    ws.onerror = () => { if (this.socket === ws) { this.fallback(); ws.close() } }
    ws.onclose = () => { if (this.socket !== ws) return; this.socket = null; if (this.started) { this.fallback(); this.scheduleReconnect() } }
  }
  private scheduleReconnect() { if (!this.started || this.retry) return; const delay = reconnectDelay(this.attempt++); this.retry = setTimeout(() => { this.retry = null; this.connect() }, delay) }
  private fallback() {
    if (!this.started) return
    if (this.state.link !== 'offline') this.update({ link: 'polling', stale: this.state.live !== null || this.state.stale })
    if (!this.pollTimer) { void this.poll(); this.pollTimer = setInterval(() => { if (!document.hidden) void this.poll() }, 15_000) }
    if (this.socket && Date.now() - this.lastHeartbeatAt >= 40_000) { const ws = this.socket; this.socket = null; ws.close(); this.scheduleReconnect() }
  }
  async poll() {
    if (!this.started || this.polling || document.hidden) return
    this.polling = true; const epoch = this.epoch; const signal = this.abort?.signal
    try {
      const response = await request('/api/snapshot/meta', null, signal)
      if (response.status !== 'ok') throw new Error('Snapshot metadata was not returned.')
      const meta = parseMeta(response.data)
      if (meta.snapshot_id !== this.state.live?.scores.snapshot_id) {
        const [scoresResult, careResult] = await Promise.all([request('/api/scores', this.tags.scores, signal), request('/api/care-gaps', this.tags.care, signal)])
        if (!this.started || epoch !== this.epoch || this.state.link === 'live') return
        const scores = scoresResult.status === 'ok' ? parseScores(scoresResult.data) : this.state.live?.scores
        const care = careResult.status === 'ok' ? parseCareGaps(careResult.data) : this.state.live?.care
        if (!scores || !care || scores.snapshot_id !== meta.snapshot_id || care.snapshot_id !== meta.snapshot_id) throw new Error('Snapshot data is incomplete or changed during refresh.')
        if (scoresResult.status === 'ok') this.tags.scores = scoresResult.etag
        if (careResult.status === 'ok') this.tags.care = careResult.etag
        this.update({ live: joinSnapshot(scores, care), mode: scores.mode })
      }
      if (!this.started || epoch !== this.epoch || this.state.link === 'live') return
      this.update({ meta, weather: meta.weather, link: 'polling', stale: meta.weather.stale === true, error: null })
    } catch (error) {
      if (this.started && epoch === this.epoch && this.state.link !== 'live') this.update({ link: 'offline', stale: this.state.live !== null, error: error instanceof Error ? error.message : 'Data is unavailable.' })
    } finally { if (epoch === this.epoch) this.polling = false }
  }
  private async refreshMeta(snapshotId: number | null) {
    const epoch = this.epoch
    try {
      const result = await request('/api/snapshot/meta', null, this.abort?.signal)
      if (!this.started || epoch !== this.epoch || result.status !== 'ok') return
      const meta = parseMeta(result.data)
      if (meta.snapshot_id === snapshotId && this.state.live?.scores.snapshot_id === snapshotId) this.update({ meta })
    } catch { /* The WebSocket snapshot remains usable without metadata. */ }
  }
  private async loadChanges() {
    const epoch = this.epoch
    try {
      const result = await request('/api/changes', null, this.abort?.signal)
      if (!this.started || epoch !== this.epoch || result.status !== 'ok') return
      const data = result.data
      const list = Array.isArray(data) ? data : data && typeof data === 'object' && 'events' in data && Array.isArray(data.events) ? data.events : []
      this.update({ changes: list, changesAvailable: true })
    } catch (error) { if (this.started && epoch === this.epoch && error instanceof ApiError && error.status === 404) this.update({ changesAvailable: false }) }
  }
}
