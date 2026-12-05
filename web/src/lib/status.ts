import type { Weather } from '../api/contracts'
import type { Link } from '../state/live'

export type ChipKind = 'live' | 'replay' | 'scenario' | 'fixture' | 'stale' | 'pass' | 'flagged' | 'gap' | 'neutral'
export type ModeChip = { kind: ChipKind; label: string }

/** Chip rules from the plan: live+is_live = LIVE; live+not live = REPLAY WEATHER; scenario; fixture. STALE is added by the caller. */
export function modeChip(mode: string | null, weather: Weather | null): ModeChip {
  if (mode === 'scenario') return { kind: 'scenario', label: 'SCENARIO' }
  if (mode === 'fixture') return { kind: 'fixture', label: 'FIXTURE' }
  if (mode === 'live') return weather?.is_live === true ? { kind: 'live', label: 'LIVE' } : { kind: 'replay', label: 'REPLAY WEATHER' }
  return { kind: 'neutral', label: 'NO DATA' }
}
export const linkWord: Record<Link, string> = { connecting: 'connecting', live: 'live', polling: 'polling', offline: 'offline' }
