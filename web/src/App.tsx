import { useEffect, useState } from 'react'
import './App.css'
import Styleguide from './views/Styleguide'

type Health = {
  status: string | null
  mode: string | null
  weather: { source: string | null; is_live: boolean | null; stale: boolean | null } | null
}

type Result<T> =
  | { state: 'loading' }
  | { state: 'error'; message: string }
  | { state: 'empty' }
  | { state: 'ready'; value: T }

const display = (value: string | null | undefined) => value ?? '—'

function SmokePage() {
  const [health, setHealth] = useState<Result<Health>>({ state: 'loading' })
  const [socket, setSocket] = useState<Result<string>>({ state: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    setHealth({ state: 'loading' })
    setSocket({ state: 'loading' })
    fetch('/api/health', { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error(`Health request failed (${response.status}).`)
        const data: Health | null = await response.json()
        setHealth(data ? { state: 'ready', value: data } : { state: 'empty' })
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setHealth({ state: 'error', message: error instanceof Error ? error.message : 'Health request failed.' })
      })

    const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
    const ws = new WebSocket(`${protocol}//${location.host}/ws/risk`)
    let received = false
    ws.onmessage = (event) => {
      if (received) return
      try {
        const message: unknown = JSON.parse(String(event.data))
        if (message && typeof message === 'object' && 'type' in message && typeof message.type === 'string') {
          received = true
          setSocket({ state: 'ready', value: message.type })
        } else {
          setSocket({ state: 'empty' })
        }
      } catch {
        setSocket({ state: 'error', message: 'The WebSocket message could not be read.' })
      }
    }
    ws.onerror = () => {
      if (!controller.signal.aborted) setSocket({ state: 'error', message: 'WebSocket connection failed.' })
    }
    ws.onclose = () => {
      if (!controller.signal.aborted) setSocket({ state: 'error', message: 'WebSocket disconnected; its last message is stale.' })
    }
    return () => { controller.abort(); ws.close() }
  }, [attempt])

  const retry = () => setAttempt((value) => value + 1)
  return (
    <main id="main-content" tabIndex={-1}>
      <header><p className="eyebrow">Houston · Planning view</p><h1>WAYMARK</h1><p>API connection check</p></header>
      <section aria-labelledby="health-title" aria-live="polite">
        <h2 id="health-title">API health</h2>
        {health.state === 'loading' && <p>Loading health…</p>}
        {health.state === 'empty' && <p>No health data is available.</p>}
        {health.state === 'error' && <p className="error">{health.message} <button onClick={retry}>Retry</button></p>}
        {health.state === 'ready' && <>
          {health.value.weather?.stale && <p className="warning">Weather data is stale.</p>}
          <dl><div><dt>Status</dt><dd>{display(health.value.status)}</dd></div>
            <div><dt>Mode</dt><dd>{display(health.value.mode)}</dd></div>
            <div><dt>Weather source</dt><dd>{display(health.value.weather?.source)}</dd></div>
            <div><dt>Live weather</dt><dd>{health.value.weather?.is_live == null ? '—' : health.value.weather.is_live ? 'Yes' : 'No'}</dd></div></dl>
        </>}
      </section>
      <section aria-labelledby="socket-title" aria-live="polite">
        <h2 id="socket-title">WebSocket</h2>
        {socket.state === 'loading' && <p>Waiting for the first message…</p>}
        {socket.state === 'empty' && <p>The first message has no type.</p>}
        {socket.state === 'error' && <p className="error">{socket.message} <button onClick={retry}>Retry</button></p>}
        {socket.state === 'ready' && <p>First message type: <strong>{socket.value}</strong></p>}
      </section>
    </main>
  )
}

function App() {
  const [hash, setHash] = useState(window.location.hash)
  useEffect(() => {
    const update = () => setHash(window.location.hash)
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  const skip = (id: string) => (event: React.MouseEvent<HTMLAnchorElement>) => { event.preventDefault(); document.getElementById(id)?.focus() }
  return <><nav className="skip-links" aria-label="Skip links"><a href="#main-content" onClick={skip('main-content')}>Skip to main content</a>{hash === '#/styleguide' && <a href="#cell-list" onClick={skip('cell-list')}>Skip to cell list</a>}</nav>{hash === '#/styleguide' ? <Styleguide /> : <SmokePage />}</>
}

export default App
