import { useCallback, useEffect, useState, useSyncExternalStore } from 'react'
import { plainError, request } from '../api/client'
import { toHospitals } from '../api/contracts'
import type { Hospital } from '../api/contracts'
import { parseCells } from '../api/contracts'
import { cellGeo } from '../map/geo'
import type { CellGeo } from '../map/geo'
import { parseHash, makeHash } from '../lib/hash'
import { LiveStore } from './live'

/** One store for the whole app so the map and every view read the same data. */
export const liveStore = new LiveStore()
export const useLive = () => useSyncExternalStore(liveStore.subscribe, liveStore.getSnapshot)

export type Statics = { collection: unknown; geo: Map<string, CellGeo>; hospitals: Hospital[] }
export type StaticState = { status: 'loading' } | { status: 'error'; message: string } | { status: 'ready'; data: Statics }
/** Cell shapes and hospitals do not change between snapshots, so they load once. */
export function useStatics(): [StaticState, () => void] {
  const [state, setState] = useState<StaticState>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const ctl = new AbortController()
    setState({ status: 'loading' })
    Promise.all([request('/api/cells', null, ctl.signal), request('/api/hospitals', null, ctl.signal)]).then(([c, h]) => {
      if (c.status !== 'ok' || h.status !== 'ok') throw new Error('The map data did not load.')
      const features = parseCells(c.data)
      setState({ status: 'ready', data: { collection: c.data, geo: cellGeo(features), hospitals: toHospitals(h.data) } })
    }).catch(error => { if (!ctl.signal.aborted) setState({ status: 'error', message: plainError(error) }) })
    return () => ctl.abort()
  }, [attempt])
  return [state, useCallback(() => setAttempt(n => n + 1), [])]
}

/** Selected cell and active view live in the URL hash so a link restores the screen. */
export function useRoute() {
  const [route, setRoute] = useState(() => parseHash(location.hash))
  useEffect(() => { const f = () => setRoute(parseHash(location.hash)); addEventListener('hashchange', f); return () => removeEventListener('hashchange', f) }, [])
  const go = useCallback((view: string, cell: string | null, at = route.at) => { location.hash = makeHash({ view, cell, at }) }, [route.at])
  return { route, go }
}
export function useReducedMotion() {
  const [reduced, setReduced] = useState(() => matchMedia('(prefers-reduced-motion: reduce)').matches)
  useEffect(() => { const q = matchMedia('(prefers-reduced-motion: reduce)'); const f = () => setReduced(q.matches); q.addEventListener('change', f); return () => q.removeEventListener('change', f) }, [])
  return reduced
}
export function useNow(intervalMs = 1000) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), intervalMs); return () => clearInterval(t) }, [intervalMs])
  return now
}
