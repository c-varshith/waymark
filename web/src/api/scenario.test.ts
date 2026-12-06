import { afterEach, describe, expect, it, vi } from 'vitest'
import profileFixture from './fixtures/scenario_profile.json'
import presetsFixture from './fixtures/scenario_presets.json'
import scoresFixture from './fixtures/scores.json'
import careFixture from './fixtures/care_gaps.json'
import { fetchScenarioSnapshot, parseScenarioPresets, parseScenarioProfile, scheduleScenarioRequest } from './scenario'

const at = '2026-12-04T14:00:00+00:00'
const weather = { source: 'scenario_replay', is_live: false, stale: false, age_seconds: null }
const scenarioScores = { ...scoresFixture, mode: 'scenario', hour_utc: at, snapshot_id: null, weather, scores: scoresFixture.scores }
const scenarioCare = { ...careFixture, mode: 'scenario', hour_utc: at, snapshot_id: null, weather, cells: careFixture.cells }
const response = (value: unknown) => new Response(JSON.stringify(value), { status: 200 })

afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })

describe('saved scenario contracts', () => {
  it('parses the pinned 24-hour profile and six presets', () => {
    const profile = parseScenarioProfile(profileFixture)
    const presets = parseScenarioPresets(presetsFixture)
    expect(profile.replay_date_local).toBe('2026-12-04')
    expect(profile.hours).toHaveLength(24)
    expect(profile.hours.find(row => row.hour_local === 8)).toMatchObject({ flagged_count: 191, care_gap_count: 32 })
    expect(presets.presets.map(row => row.id)).toEqual(['quietest', 'morning_rush', 'midday', 'evening_rush', 'late_night', 'peak_flagged'])
  })
  it('rejects a profile without all 24 local hours', () => expect(() => parseScenarioProfile({ ...profileFixture, hours: profileFixture.hours.slice(1) })).toThrow('Invalid scenario profile hours'))
  it('loads one scenario hour without replacing or relabelling live data', async () => {
    const fetchMock = vi.fn(async (path: string) => response(path.startsWith('/api/scores?') ? scenarioScores : scenarioCare))
    vi.stubGlobal('fetch', fetchMock)
    const controller = new AbortController()
    const result = await fetchScenarioSnapshot(at, controller.signal)
    expect(result.scores.mode).toBe('scenario')
    expect(result.care.weather.source).toBe('scenario_replay')
    expect(result.scores.hour_utc).toBe(at)
    expect(fetchMock.mock.calls.map(call => call[0])).toEqual([`/api/scores?at=${encodeURIComponent(at)}`, `/api/care-gaps?at=${encodeURIComponent(at)}`])
  })
  it('rejects a live or stale response from the scenario route', async () => {
    vi.stubGlobal('fetch', vi.fn(async (path: string) => response(path.startsWith('/api/scores?') ? { ...scenarioScores, mode: 'live' } : scenarioCare)))
    await expect(fetchScenarioSnapshot(at, new AbortController().signal)).rejects.toThrow('Scenario response labels did not match the saved replay')
  })
  it('debounces scenario loads for 150 ms and aborts cancelled work', async () => {
    vi.useFakeTimers()
    const load = vi.fn(async () => 'loaded')
    const onSuccess = vi.fn()
    const onFailure = vi.fn()
    const cancel = scheduleScenarioRequest(load, onSuccess, onFailure)
    await vi.advanceTimersByTimeAsync(149)
    expect(load).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)
    expect(load).toHaveBeenCalledTimes(1)
    await Promise.resolve()
    expect(onSuccess).toHaveBeenCalledWith('loaded')
    cancel()

    const cancelBeforeStart = scheduleScenarioRequest(load, onSuccess, onFailure)
    cancelBeforeStart()
    await vi.advanceTimersByTimeAsync(150)
    expect(load).toHaveBeenCalledTimes(1)
  })
})
