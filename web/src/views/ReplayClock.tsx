import { useState } from 'react'
import type { CSSProperties } from 'react'
import type { ScenarioPreset, ScenarioProfile } from '../api/scenario'
import type { Snapshot } from '../state/live'
import { Button, Chip } from '../ui/components'

const PRESET_LABELS: Record<ScenarioPreset['id'], string> = {
  quietest: 'Quietest saved hour', morning_rush: 'Morning rush', midday: 'Midday',
  evening_rush: 'Evening rush', late_night: 'Late night', peak_flagged: 'Peak flagged hour',
}
function utcHour(value: string) { return new Date(value).getTime() }
function localHour(at: string | null) {
  if (!at) return 8
  const hour = new Intl.DateTimeFormat('en-US', { timeZone: 'America/Chicago', hour: '2-digit', hour12: false }).format(new Date(at))
  return Number(hour) % 24
}
function hourText(hour: number) { return `${String(hour).padStart(2, '0')}:00` }

type Props = {
  at: string | null
  profile: ScenarioProfile | null
  presets: ScenarioPreset[]
  profileLoading: boolean
  profileError: string | null
  replayLoading: boolean
  replayError: string | null
  replay: Snapshot | null
  onOpen: () => void
  onSelectHour: (at: string) => void
  onBackToLive: () => void
  onRetryProfile: () => void
  onRetryReplay: () => void
}

export function ReplayClock(props: Props) {
  const active = Boolean(props.at)
  const [open, setOpen] = useState(false)
  const [manualHour, setManualHour] = useState(() => localHour(null))
  const expanded = open || active
  const routeHour = props.at && props.profile ? props.profile.hours.find(row => utcHour(row.hour_utc) === utcHour(props.at!))?.hour_local : null
  const selectedHour = routeHour ?? manualHour
  const current = props.profile?.hours[selectedHour] ?? null
  const requested = props.profile?.hours.find(row => row.hour_utc === props.at) ?? null
  const displayedHour = requested?.hour_local ?? localHour(props.at)
  const snapshotHour = props.replay?.scores.hour_utc
  const staleReplay = active && props.replayError && snapshotHour !== props.at
  const maximum = Math.max(1, ...(props.profile?.hours.map(row => row.flagged_count) ?? [1]))
  const chooseHour = (hour: number) => {
    const item = props.profile?.hours[hour]
    if (!item) return
    setManualHour(hour)
    props.onSelectHour(item.hour_utc)
  }

  return <section className={`replay-clock${active ? ' replay-clock--active' : ''}`} aria-label="Saved scenario replay">
    {active && <div className="replay-clock__activebar">
      <Chip kind="scenario">SCENARIO {hourText(displayedHour)}</Chip>
      <p>The real model run on saved replay weather for {hourText(displayedHour)} Houston time; not a forecast. Saved replay day: {props.profile?.replay_date_local ?? '2026-12-04'}.</p>
      <Button small variant="secondary" onClick={props.onBackToLive}>Back to live</Button>
    </div>}
    {!active && <Button icon="clock" onClick={() => { setOpen(value => !value); if (!open) props.onOpen() }} aria-expanded={expanded}>Replay an hour of the day</Button>}
    {expanded && <div className="replay-clock__body">
      {props.profileLoading && <p role="status">Loading the saved Houston day…</p>}
      {props.profileError && <p className="replay-clock__error" role="alert">{props.profileError} <Button small onClick={props.onRetryProfile}>Retry profile</Button></p>}
      {props.profile && <>
        <p className="replay-clock__note">Saved replay from {props.profile.replay_date_local}. Preset labels describe hours in this saved day, not typical conditions.</p>
        <div className="replay-clock__slider">
          <label htmlFor="replay-hour">Houston local hour</label>
          <input id="replay-hour" type="range" min="0" max="23" step="1" value={selectedHour}
            aria-valuetext={`${hourText(selectedHour)} Houston time, ${current?.flagged_count ?? '—'} flagged`}
            onChange={event => chooseHour(Number(event.currentTarget.value))} />
          <output htmlFor="replay-hour">{hourText(selectedHour)} Houston · {current?.flagged_count ?? '—'} flagged</output>
        </div>
        <div className="replay-hours" role="group" aria-label="Flagged cells by Houston hour">
          {props.profile.hours.map(row => <button type="button" key={row.hour_local} className={`replay-hour${row.care_gap_count > 0 ? ' replay-hour--gaps' : ''}${selectedHour === row.hour_local ? ' replay-hour--selected' : ''}`}
            style={{ '--bar-height': `${Math.max(3, row.flagged_count / maximum * 48)}px` } as CSSProperties}
            title={`${hourText(row.hour_local)} Houston · ${row.flagged_count} flagged · ${row.care_gap_count} care gaps`}
            aria-label={`${hourText(row.hour_local)} Houston, ${row.flagged_count} flagged, ${row.care_gap_count} care gaps`}
            aria-pressed={selectedHour === row.hour_local} onClick={() => chooseHour(row.hour_local)}>
            <span className="replay-hour__count">{row.flagged_count}</span><span className="replay-hour__bar" />
            {row.care_gap_count > 0 && <span className="replay-hour__gap" aria-hidden="true" />}
            <span className="replay-hour__label">{String(row.hour_local).padStart(2, '0')}</span>
          </button>)}
        </div>
        <p className="replay-clock__legend">Bar height shows flagged cells; the small marker indicates one or more care gaps.</p>
        <div className="replay-presets" aria-label="Saved hour presets">
          {props.presets.map(preset => <Button key={preset.id} small variant="quiet" onClick={() => chooseHour(preset.hour_local)}>
            {PRESET_LABELS[preset.id]} · {hourText(preset.hour_local)}
          </Button>)}
        </div>
        {props.replayLoading && <p role="status">Loading scenario scores; the previous scenario remains visible until this hour is ready.</p>}
        {staleReplay && <p className="replay-clock__error" role="alert">Could not load {hourText(displayedHour)}. {props.replay ? 'Showing the last loaded scenario.' : 'Scenario scores are unavailable.'} <Button small onClick={props.onRetryReplay}>Retry</Button></p>}
      </>}
    </div>}
  </section>
}
