import { useEffect, useState } from 'react'
import type { ChangeEvent, ChangeKind } from '../api/contracts'
import { formatIndex, formatInt, formatKm, relativeTime, shortCell } from '../lib/format'
import type { LiveState } from '../state/live'
import { visibleChanges } from '../state/changeView'
import type { ChangeFilter } from '../state/changeView'
import { TopCells } from '../panels/TopCells'
import { Icon } from '../ui/icons'
import { Panel } from '../ui/components'

const labels: Record<ChangeKind, { word: string; icon: 'flag' | 'check' | 'hospital' | 'trend' }> = {
  newly_flagged: { word: 'Newly flagged', icon: 'flag' },
  cleared: { word: 'Cleared', icon: 'check' },
  care_gap_opened: { word: 'Care gap opened', icon: 'hospital' },
  care_gap_closed: { word: 'Care gap closed', icon: 'hospital' },
  riser: { word: 'Riser', icon: 'trend' },
}

function delta(value: number | null | undefined) {
  if (value == null) return '—'
  return value > 0 ? `+${formatInt(value)}` : value < 0 ? `−${formatInt(Math.abs(value))}` : '0'
}

function Summary({ state, feedState, now }: { state: LiveState; feedState: LiveState; now: number }) {
  const isScenario = state.mode === 'scenario'
  const summary = isScenario || state.stale ? null : state.changesSummary
  const latest = feedState.changes[0]
  const flagged = isScenario ? state.live?.scores.flagged_count : summary?.flagged_count
  const gaps = isScenario ? state.live?.care.care_gap_count : summary?.care_gap_count
  return <div className="change-summary" aria-label="Current change summary">
    <div><span>Flagged now</span><strong>{formatInt(flagged)}</strong><small>Change {delta(isScenario ? null : summary?.flagged_delta)}</small></div>
    <div><span>Care gaps now</span><strong>{formatInt(gaps)}</strong><small>Change {delta(isScenario ? null : summary?.care_gap_delta)}</small></div>
    <div><span>Last change</span><strong>{latest ? relativeTime(latest.hour_utc, now) : '—'}</strong><small>{latest ? shortCell(latest.cell) : 'No recent event'}</small></div>
  </div>
}

function ChangeRow({ event, highlighted, now, onSelect }: { event: ChangeEvent; highlighted: boolean; now: number; onSelect: (cell: string) => void }) {
  const detail = labels[event.kind]
  const hasIndex = event.risk_before != null || event.risk_after != null
  return <li className={`change-row${highlighted ? ' change-row--new' : ''}`}>
    <button type="button" className="change-row__button" onClick={() => onSelect(event.cell)} aria-label={`${detail.word}, cell ${event.cell}`}>
      <Icon name={detail.icon} size={19} />
      <span className="change-row__body"><strong>{detail.word}</strong><span className="mono">{shortCell(event.cell)}</span>
        {hasIndex && <span className="change-row__values">Index {formatIndex(event.risk_before)} → {formatIndex(event.risk_after)}</span>}
        {(event.kind === 'care_gap_opened' || event.kind === 'care_gap_closed') && <span className="change-row__hospital">{event.hospital_name ?? 'Listed hospital'} · {formatKm(event.hospital_km)} straight-line</span>}
      </span>
      <time dateTime={event.hour_utc}>{relativeTime(event.hour_utc, now)}</time>
    </button>
  </li>
}

export function ChangeFeed({ state, feedState = state, onSelect }: { state: LiveState; feedState?: LiveState; onSelect: (cell: string) => void }) {
  const [filter, setFilter] = useState<ChangeFilter>('all')
  const [now, setNow] = useState(0)
  useEffect(() => {
    const start = setTimeout(() => setNow(Date.now()), 0)
    const timer = setInterval(() => setNow(Date.now()), 10_000)
    return () => { clearTimeout(start); clearInterval(timer) }
  }, [])
  const events = visibleChanges(feedState.changes, filter)
  return <section className="change-area" aria-label="Live changes and top cells">
    <Panel title={state.mode === 'scenario' ? 'Changing now · live feed' : 'Changing now'} className="change-feed" actions={<div className="change-filters" role="group" aria-label="Filter changes">
      {(['all', 'flags', 'care'] as const).map(key => <button key={key} type="button" aria-pressed={filter === key} onClick={() => setFilter(key)}>{key === 'all' ? 'All' : key === 'flags' ? 'Flags' : 'Care gaps'}</button>)}
    </div>}>
      <Summary state={state} feedState={feedState} now={now} />
      <p className="sr-only" aria-live="polite" aria-atomic="true">{feedState.changeAnnouncement}</p>
      {feedState.stale && <p className="change-stale" role="status">Weather is stale. The last good snapshot is retained; no new change rows are being added.</p>}
      {!feedState.stale && feedState.changesAvailable === false && <p className="change-stale" role="status">The change feed is unavailable. The model refreshes every minute.</p>}
      {events.length ? <ol className="change-list">{events.map(event => <ChangeRow key={event.id} event={event} highlighted={(feedState.newChangeUntil[event.id] ?? 0) > now} now={now} onSelect={onSelect} />)}</ol> : <p className="change-empty">{feedState.stale ? 'No new changes are available while weather is stale.' : 'No changes since you opened this page; the model refreshes every minute.'}</p>}
    </Panel>
    <div id="cell-list" tabIndex={-1}><Panel title="Top cells now" className="change-topcells">
      <TopCells rows={state.live?.rows ?? []} snapshotId={state.live?.scores.snapshot_id ?? null} selected={null} onSelect={onSelect} />
    </Panel></div>
  </section>
}

