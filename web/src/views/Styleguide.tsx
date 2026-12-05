import { useId, useState } from 'react'
import { Banner, Button, Chip, Dialog, Drawer, EmptyState, ErrorState, Panel, Range, Skeleton, Stat, Switch, Table, Tabs, tabPanelProps, useToast } from '../ui/components'
import { Wordmark } from '../ui/Logo'
import { RISK_CLASSES } from '../map/risk'
import type { ChipKind } from '../lib/status'
import '../styles/guide.css'

const TOKENS: [string, string][] = [['asphalt', '#1E2327'], ['ink', '#333B42'], ['concrete', '#F4F5F3'], ['paper', '#FFFFFF'], ['line', '#D5D8D2'], ['lane yellow', '#F5B700'], ['sign green', '#0B6B50'], ['steel', '#2F5583'], ['brick', '#B3412F'], ['grey', '#5A6470']]
const CHIPS: [ChipKind, string][] = [['live', 'LIVE'], ['replay', 'REPLAY WEATHER'], ['scenario', 'SCENARIO 17:00'], ['fixture', 'FIXTURE'], ['stale', 'STALE'], ['pass', 'PASS'], ['flagged', 'FLAGGED'], ['gap', 'CARE GAP'], ['neutral', 'NO DATA']]
const dark = (t: string) => ['asphalt', 'sign green', 'steel', 'brick', 'grey', 'ink'].includes(t)

export default function Styleguide() {
  const toast = useToast()
  const [tab, setTab] = useState('one'); const tabId = useId()
  const [on, setOn] = useState(true); const [hour, setHour] = useState(17)
  const [dialog, setDialog] = useState(false); const [drawer, setDrawer] = useState(false)
  return <div className="guide">
    <nav className="skip-links" aria-label="Skip links"><a href="#main-content">Skip to main content</a><a href="#cell-list">Skip to cell list</a></nav>
    <header className="guide__head on-dark"><Wordmark /><div><h1>Style guide</h1><p>Every token, component and state. <a href="#/map">Back to the map</a></p></div></header>
    <main id="main-content" tabIndex={-1} className="guide__main">
      <Panel title="Colour tokens"><ul className="tokens" id="cell-list" tabIndex={-1}>{TOKENS.map(([n, h]) => <li key={n} style={{ background: h, color: dark(n) ? '#fff' : '#1E2327' }}><strong>{n}</strong><span>{h}</span></li>)}</ul></Panel>
      <Panel title="Risk ramp (greyscale-safe) and flagged, no data">
        <div className="ramp">{RISK_CLASSES.map(c => <div key={c.id} style={{ background: c.color, color: c.id >= 4 ? '#fff' : '#1E2327' }}><strong>{c.range}</strong><span>{c.name}</span></div>)}
          <div className="ramp__flag"><strong>95 or more</strong><span>asphalt outline</span></div><div className="ramp__none"><strong>No data</strong><span>grey hatch</span></div></div>
        <div className="ramp ramp--grey" aria-hidden="true">{RISK_CLASSES.map(c => <div key={c.id} style={{ background: c.color }} />)}</div>
      </Panel>
      <Panel title="Type: Overpass">
        <h1>Heading one 800</h1><h2>Heading two 800</h2><h3>Heading three 700</h3><p>Body copy at 17 px on desktop, 16 px on phones. Numbers use tabular figures: 0123456789 · 96.4 · 4.4 km.</p><p className="mono">89446c06923ffff (monospace for cell ids)</p>
      </Panel>
      <Panel title="Button"><div className="guide__row">
        <Button variant="primary">Primary</Button><Button>Secondary</Button><Button variant="quiet">Quiet</Button><Button variant="danger">Danger</Button>
        <Button icon="copy">With icon</Button><Button loading>Loading</Button><Button disabled>Disabled</Button><Button small>Small</Button><Button icon="x" aria-label="Close" /></div></Panel>
      <Panel title="Chip: always an icon and a word"><div className="guide__row">{CHIPS.map(([k, l]) => <Chip key={l} kind={k}>{l}</Chip>)}</div></Panel>
      <Panel title="Stat"><div className="guide__grid"><Stat label="Flagged now" value="12" hint="+2 since last snapshot" tone="asphalt" /><Stat label="Care-gap cells" value="0" tone="green" hint="no gap this hour" /><Stat label="D75" value="3.563 km" tone="yellow" /><Stat label="Hospitals" value="28" tone="steel" /><Stat label="Missing value" value="—" tone="grey" hint="shown as a dash, never 0" /></div></Panel>
      <Panel title="Banner"><div className="stack"><Banner title="Info">Checking for new snapshots every 15 seconds.</Banner><Banner tone="warning" title="Weather data is stale.">Flag counts are hidden until fresh weather arrives.</Banner><Banner tone="error" title="The data feed is offline." action={<Button small>Retry</Button>}>Check that the API is running.</Banner></div></Panel>
      <Panel title="Skeleton, empty, error"><div className="guide__grid guide__grid--3"><Skeleton lines={4} /><EmptyState title="No changes yet" icon="list">Nothing has changed since you opened this page.</EmptyState><ErrorState message="The WAYMARK server cannot be reached." onRetry={() => toast('Retrying…')} /></div></Panel>
      <Panel title="Tabs, switch, range">
        <Tabs label="Example tabs" value={tab} onChange={setTab} tabs={[{ id: 'one', label: 'Contributors' }, { id: 'two', label: 'Care' }, { id: 'three', label: 'Report' }]} />
        <div {...tabPanelProps(tabId, tab)}>Panel for “{tab}”. Arrow keys move between tabs.</div>
        <div className="guide__row"><Switch checked={on} onChange={setOn} label={on ? 'Show all 13' : 'Top 9 only'} /><Switch checked={false} onChange={() => {}} label="Disabled" disabled /></div>
        <div className="guide__narrow"><Range label="Replay hour" value={hour} min={0} max={23} onChange={setHour} valueText={`${hour}:00 Houston time`} /></div></Panel>
      <Panel title="Table" flush><Table caption="Example ranked cells" rowKey={r => r.c} rows={[{ c: '89446c06…927', i: 96.4, k: 4.4 }, { c: '89446c06…933', i: 71.0, k: 2.1 }]} columns={[{ key: 'c', header: 'Cell', render: r => <span className="mono">{r.c}</span> }, { key: 'i', header: 'Index', numeric: true, render: r => r.i.toFixed(1) }, { key: 'k', header: 'Hospital', numeric: true, render: r => `${r.k.toFixed(1)} km` }]} /></Panel>
      <Panel title="Dialog, drawer, toast"><div className="guide__row"><Button onClick={() => setDialog(true)}>Open dialog</Button><Button onClick={() => setDrawer(true)}>Open drawer</Button><Button onClick={() => toast('Cell id copied.')}>Info toast</Button><Button variant="danger" onClick={() => toast('Could not reach the server.', 'error')}>Error toast</Button></div></Panel>
    </main>
    <Dialog open={dialog} onClose={() => setDialog(false)} title="Create action" footer={<><Button variant="quiet" onClick={() => setDialog(false)}>Cancel</Button><Button variant="primary" onClick={() => setDialog(false)}>Create</Button></>}><p>Focus is trapped here. Escape closes it and returns focus to the button that opened it.</p></Dialog>
    <Drawer open={drawer} onClose={() => setDrawer(false)} title="Action detail"><p>A side drawer with the same focus rules.</p></Drawer>
  </div>
}
