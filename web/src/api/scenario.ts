import { request } from './client'
import { parseCareGaps, parseScores, parseWeather } from './contracts'
import type { CareGaps, Scores, Weather } from './contracts'

export type ScenarioHour = { hour_utc: string; hour_local: number; local_label: string; flagged_count: number; care_gap_count: number; max_risk: number }
export type ScenarioProfile = { mode: 'scenario'; replay_date_local: string; weather: Weather; hours: ScenarioHour[] }
export type PresetId = 'quietest' | 'morning_rush' | 'midday' | 'evening_rush' | 'late_night' | 'peak_flagged'
export type ScenarioPreset = ScenarioHour & { id: PresetId }
export type ScenarioPresets = { mode: 'scenario'; weather: Weather; presets: ScenarioPreset[] }

function record(value: unknown, name: string): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error(`Invalid ${name}`)
  return value as Record<string, unknown>
}
function text(value: unknown, name: string): string {
  if (typeof value !== 'string' || !value) throw new Error(`Invalid ${name}`)
  return value
}
function integer(value: unknown, name: string): number {
  if (typeof value !== 'number' || !Number.isInteger(value)) throw new Error(`Invalid ${name}`)
  return value
}
function hour(value: unknown): ScenarioHour {
  const item = record(value, 'scenario hour')
  const hourLocal = integer(item.hour_local, 'hour_local')
  if (hourLocal < 0 || hourLocal > 23) throw new Error('Invalid hour_local')
  for (const key of ['flagged_count', 'care_gap_count', 'max_risk'] as const) {
    if (typeof item[key] !== 'number' || !Number.isFinite(item[key])) throw new Error(`Invalid ${key}`)
  }
  return { hour_utc: text(item.hour_utc, 'hour_utc'), hour_local: hourLocal, local_label: text(item.local_label, 'local_label'), flagged_count: item.flagged_count as number, care_gap_count: item.care_gap_count as number, max_risk: item.max_risk as number }
}
const PRESET_IDS: PresetId[] = ['quietest', 'morning_rush', 'midday', 'evening_rush', 'late_night', 'peak_flagged']
export function parseScenarioProfile(value: unknown): ScenarioProfile {
  const item = record(value, 'scenario profile')
  const hours = Array.isArray(item.hours) ? item.hours.map(hour) : []
  if (item.mode !== 'scenario' || hours.length !== 24 || new Set(hours.map(row => row.hour_local)).size !== 24) throw new Error('Invalid scenario profile hours')
  return { mode: 'scenario', replay_date_local: text(item.replay_date_local, 'replay_date_local'), weather: parseWeather(item.weather), hours: hours.sort((a, b) => a.hour_local - b.hour_local) }
}
export function parseScenarioPresets(value: unknown): ScenarioPresets {
  const item = record(value, 'scenario presets')
  if (item.mode !== 'scenario' || !Array.isArray(item.presets)) throw new Error('Invalid scenario presets')
  const presets = item.presets.map((entry) => {
    const row = record(entry, 'scenario preset')
    const id = text(row.id, 'preset id')
    if (!PRESET_IDS.includes(id as PresetId)) throw new Error(`Invalid preset id: ${id}`)
    return { ...hour(row), id: id as PresetId }
  })
  if (presets.length !== PRESET_IDS.length || PRESET_IDS.some(id => !presets.some(row => row.id === id))) throw new Error('Invalid scenario preset set')
  return { mode: 'scenario', weather: parseWeather(item.weather), presets }
}

export async function fetchScenarioProfile(signal: AbortSignal): Promise<ScenarioProfile> {
  const response = await request('/api/scenario/profile', null, signal)
  if (response.status !== 'ok') throw new Error('Scenario profile was not returned')
  return parseScenarioProfile(response.data)
}
export async function fetchScenarioPresets(signal: AbortSignal): Promise<ScenarioPresets> {
  const response = await request('/api/scenario/presets', null, signal)
  if (response.status !== 'ok') throw new Error('Scenario presets were not returned')
  return parseScenarioPresets(response.data)
}
export async function fetchScenarioSnapshot(at: string, signal: AbortSignal): Promise<{ scores: Scores; care: CareGaps }> {
  const query = `?at=${encodeURIComponent(at)}`
  const [scoresResponse, careResponse] = await Promise.all([
    request(`/api/scores${query}`, null, signal),
    request(`/api/care-gaps${query}`, null, signal),
  ])
  if (scoresResponse.status !== 'ok' || careResponse.status !== 'ok') throw new Error('Scenario data was not returned')
  const scores = parseScores(scoresResponse.data)
  const care = parseCareGaps(careResponse.data)
  if (scores.mode !== 'scenario' || care.mode !== 'scenario' || scores.weather.source !== 'scenario_replay' || care.weather.source !== 'scenario_replay' || scores.weather.stale || care.weather.stale) throw new Error('Scenario response labels did not match the saved replay')
  if (scores.hour_utc !== care.hour_utc || scores.hour_utc !== at) {
    const requestedHour = new Date(at).getTime()
    const returnedHour = new Date(scores.hour_utc ?? '').getTime()
    if (!Number.isFinite(requestedHour) || !Number.isFinite(returnedHour) || Math.floor(requestedHour / 3_600_000) !== Math.floor(returnedHour / 3_600_000) || care.hour_utc !== scores.hour_utc) throw new Error('Scenario hours do not match')
  }
  return { scores, care }
}

/** Schedule one replaceable scenario load; cleanup cancels the timer and aborts any in-flight requests. */
export function scheduleScenarioRequest<T>(load: (signal: AbortSignal) => Promise<T>, onSuccess: (value: T) => void, onFailure: (error: unknown) => void, delayMs = 150) {
  const controller = new AbortController()
  const timer = setTimeout(() => {
    void load(controller.signal).then(value => {
      if (!controller.signal.aborted) onSuccess(value)
    }).catch(error => {
      if (!controller.signal.aborted) onFailure(error)
    })
  }, delayMs)
  return () => { clearTimeout(timer); controller.abort() }
}
