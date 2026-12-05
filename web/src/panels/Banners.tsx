import { Banner, Button } from '../ui/components'
import type { LiveState } from '../state/live'

export function Banners({ state }: { state: LiveState }) {
  return <>
    {state.link === 'offline' && <Banner tone="error" title="The data feed is offline." action={<Button small onClick={() => location.reload()}>Reload</Button>}>The map shows the last good data. Check that the API is running on port 8000; the page retries by itself.</Banner>}
    {state.link === 'polling' && <Banner tone="info" title="Live push is paused.">Checking for new snapshots every 15 seconds instead.</Banner>}
    {state.stale && state.link !== 'offline' && <Banner tone="warning" title="Weather data is stale.">Flag counts are hidden until fresh weather arrives; the cells show the last good index.</Banner>}
    {state.error && state.link === 'live' && !state.stale && <Banner tone="warning" title="The feed reported a problem.">{state.error}</Banner>}
  </>
}
