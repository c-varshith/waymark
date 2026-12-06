import { useCallback, useEffect, useRef } from 'react'

/** Minimum gap between two focus-triggered reloads, so focus and visibility events firing together load once. */
export const FOCUS_REFRESH_GAP_MS = 1000

/**
 * Runs `load` now, every `intervalMs` while the tab is visible, and again when the tab or window regains focus.
 * Returns a function that reloads immediately (for a Refresh button). `load` receives an AbortSignal that is
 * aborted when the component unmounts or `enabled` turns false.
 */
export function useAutoRefresh(load: (signal: AbortSignal) => Promise<void>, enabled = true, intervalMs = 30_000): () => void {
  const loadRef = useRef(load)
  const runRef = useRef<() => void>(() => {})
  useEffect(() => { loadRef.current = load })
  useEffect(() => {
    if (!enabled) { runRef.current = () => {}; return }
    const controller = new AbortController()
    let last = 0
    const run = () => { last = Date.now(); void loadRef.current(controller.signal) }
    runRef.current = run
    const onWake = () => { if (document.visibilityState === 'visible' && Date.now() - last > FOCUS_REFRESH_GAP_MS) run() }
    const timer = window.setInterval(() => { if (document.visibilityState === 'visible') run() }, intervalMs)
    document.addEventListener('visibilitychange', onWake)
    window.addEventListener('focus', onWake)
    run()
    return () => {
      controller.abort(); clearInterval(timer)
      document.removeEventListener('visibilitychange', onWake); window.removeEventListener('focus', onWake)
      runRef.current = () => {}
    }
  }, [enabled, intervalMs])
  return useCallback(() => runRef.current(), [])
}
