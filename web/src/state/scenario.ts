import { useEffect, useState } from 'react'
import { plainError } from '../api/client'
import { fetchScenarioPresets, fetchScenarioProfile, fetchScenarioSnapshot, scheduleScenarioRequest } from '../api/scenario'
import type { ScenarioPreset, ScenarioProfile } from '../api/scenario'
import { liveStore, useLive } from './instance'

export type ScenarioUIState = {
  profile: ScenarioProfile | null
  presets: ScenarioPreset[]
  profileLoading: boolean
  profileError: string | null
  replayLoading: boolean
  replayError: string | null
  retryProfile: () => void
  retryReplay: () => void
}

export function useScenario(enabled: boolean, at: string | null): ScenarioUIState {
  const live = useLive()
  const [profile, setProfile] = useState<ScenarioProfile | null>(null)
  const [presets, setPresets] = useState<ScenarioPreset[]>([])
  const [profileError, setProfileError] = useState<string | null>(null)
  const [profileRetry, setProfileRetry] = useState(0)
  const [replayFailure, setReplayFailure] = useState<{ at: string; retry: number; message: string } | null>(null)
  const [replayRetry, setReplayRetry] = useState(0)

  useEffect(() => {
    if (!enabled) return
    const controller = new AbortController()
    Promise.all([fetchScenarioProfile(controller.signal), fetchScenarioPresets(controller.signal)]).then(([nextProfile, nextPresets]) => {
      if (controller.signal.aborted) return
      setProfile(nextProfile)
      setPresets(nextPresets.presets)
      setProfileError(null)
    }).catch(error => {
      if (!controller.signal.aborted) setProfileError(plainError(error))
    })
    return () => controller.abort()
  }, [enabled, profileRetry])

  useEffect(() => {
    if (!at) {
      liveStore.clearReplay()
      return
    }
    return scheduleScenarioRequest(
      signal => fetchScenarioSnapshot(at, signal),
      ({ scores, care }) => liveStore.setReplay(scores, care),
      error => setReplayFailure({ at, retry: replayRetry, message: plainError(error) }),
    )
  }, [at, replayRetry])

  const replayError = replayFailure?.at === at && replayFailure.retry === replayRetry ? replayFailure.message : null
  const replayHourMatches = Boolean(at && live.replay?.scores.hour_utc && Math.floor(new Date(at).getTime() / 3_600_000) === Math.floor(new Date(live.replay.scores.hour_utc).getTime() / 3_600_000))
  const replayLoading = Boolean(at && !replayHourMatches && !replayError)

  return {
    profile, presets, profileLoading: enabled && !profile && !profileError, profileError, replayLoading, replayError,
    retryProfile: () => { setProfile(null); setPresets([]); setProfileError(null); setProfileRetry(value => value + 1) },
    retryReplay: () => setReplayRetry(value => value + 1),
  }
}
