import { Chip } from '../ui/components'
import { Icon } from '../ui/icons'
import { modeChip, linkWord } from '../lib/status'
import { formatAge, formatCountdown, formatInt, hourParts } from '../lib/format'
import type { LiveState } from '../state/live'
import { summarize } from '../map/risk'
import { useNow } from '../state/instance'

/** Always visible: what the data is and how fresh it is. */
export function StatusBar({ state, scenarioAt = null }: { state: LiveState; scenarioAt?: string | null }) {
  const now = useNow(1000)
  const snap = state.live
  const chip = modeChip(state.mode, state.weather)
  const hour = hourParts(snap?.scores.hour_utc)
  const scenarioHourAt = scenarioAt ?? snap?.scores.hour_utc
  const scenarioHour = state.mode === 'scenario' && scenarioHourAt ? new Intl.DateTimeFormat('en-GB', { timeZone: 'America/Chicago', hour: '2-digit', hour12: false }).format(new Date(scenarioHourAt)) : null
  const stale = state.stale || state.weather?.stale === true
  const sum = snap ? summarize(snap.rows) : null
  const flagged = stale || !sum ? '—' : formatInt(snap?.scores.flagged_count ?? sum.flagged)
  const gaps = stale || !sum ? '—' : formatInt(snap?.care.care_gap_count ?? sum.gaps)
  return (
    <div className="statusbar on-dark" role="region" aria-label="Data status">
      <div className="statusbar__row">
        <Chip kind={chip.kind}>{scenarioHour ? `${chip.label} ${scenarioHour}:00` : chip.label}</Chip>
        {stale && <Chip kind="stale">STALE</Chip>}
        <span className="sb"><span className="sb__k">Weather</span><span className="sb__v">{state.weather ? `${state.weather.source ?? '—'} (${formatAge(state.weather.age_seconds)} old)` : '—'}</span></span>
        <span className="sb"><span className="sb__k">Valid hour</span><span className="sb__v">{hour ? `${hour.local} Houston (${hour.utc})` : '—'}</span></span>
        <span className="sb"><span className="sb__k">Snapshot</span><span className="sb__v">{snap?.scores.snapshot_id ?? '—'}</span></span>
        <span className="sb"><span className="sb__k">Next update</span><span className="sb__v">{formatCountdown(state.meta?.next_score_utc, now)}</span></span>
        <span className="sb"><span className="sb__k">Flagged</span><span className="sb__v">{flagged}</span></span>
        <span className="sb"><span className="sb__k">Care gaps</span><span className="sb__v">{gaps}</span></span>
        <span className={`linkdot linkdot--${state.link}`} role="status"><Icon name={state.link === 'offline' ? 'x' : state.link === 'live' ? 'radio' : 'refresh'} />{linkWord[state.link]}</span>
      </div>
    </div>
  )
}
