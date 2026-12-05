import { useState } from 'react'
import { Banner, Button, Chip, EmptyState, ErrorState, Modal, Panel, Range, Skeleton, Stat, Switch, Table, Tabs, Toast } from '../ui/components'

export default function Styleguide() {
  const [tab, setTab] = useState(0)
  const [on, setOn] = useState(false)
  const [onExample, setOnExample] = useState(true)
  const [value, setValue] = useState(45)
  const [modal, setModal] = useState<'dialog' | 'drawer' | null>(null)
  const [toast, setToast] = useState('')
  return <main className="styleguide" id="main-content" tabIndex={-1}>
    <header className="styleguide__header"><p className="eyebrow">WAYMARK · DESIGN SYSTEM</p><h1>Style guide</h1><p>Components and states for the Houston planning view.</p></header>
    <div className="guide-grid">
      <Panel title="Buttons"><div className="cluster"><Button variant="primary">Primary action</Button><Button>Secondary</Button><Button variant="quiet">Quiet</Button><Button variant="danger">Danger</Button><Button disabled>Disabled</Button><Button loading>Loading</Button></div></Panel>
      <Panel title="Status chips"><div className="cluster"><Chip tone="live" icon="●">LIVE</Chip><Chip tone="replay" icon="◷">REPLAY WEATHER</Chip><Chip tone="scenario" icon="◷">SCENARIO</Chip><Chip icon="!">STALE</Chip><Chip tone="error" icon="!">ERROR</Chip></div></Panel>
      <Panel title="Statistics"><div className="cluster"><Stat label="Relative index" value="76.4" detail="0 to 100"/><Stat label="Missing value" value={null} detail="Unavailable"/></div></Panel>
      <Panel title="Banners"><div className="stack"><Banner>Information: new data is available.</Banner><Banner tone="warning">Stale: showing the last available data.</Banner><Banner tone="error">Error: data could not be loaded.</Banner></div></Panel>
      <Panel title="Data states"><div className="stack"><div><h3>Loading</h3><Skeleton /></div><div><h3>Empty</h3><EmptyState>No records are available yet.</EmptyState></div><div><h3>Error</h3><ErrorState onRetry={() => setToast('Retry selected')}>Check the connection and try again.</ErrorState></div><div><h3>Stale</h3><Banner tone="warning">Showing the last available data. <Chip icon="!">STALE</Chip></Banner></div></div></Panel>
      <Panel title="Tabs and controls"><Tabs tabs={['Overview', 'Details', 'History']} selected={tab} onSelect={setTab}/><div className="stack controls"><Switch label="Example switch" checked={on} onChange={setOn}/><Switch label="On switch" checked={onExample} onChange={setOnExample}/><Switch label="Disabled switch" checked={false} onChange={() => {}} disabled/><Range label="Example range" value={value} onChange={setValue}/><Range label="Disabled range" value={30} onChange={() => {}} disabled/></div></Panel>
      <Panel title="Table"><Table headers={['Cell', 'Relative index', 'State']} rows={[[<code>89446c…</code>, '76.4', <Chip tone="live" icon="✓">AVAILABLE</Chip>], ['—', null, <Chip icon="!">STALE</Chip>]]}/></Panel>
      <Panel title="Dialogs, drawer and toast"><div className="cluster"><Button onClick={() => setModal('dialog')}>Open dialog</Button><Button onClick={() => setModal('drawer')}>Open drawer</Button><Button onClick={() => setToast('Changes saved')}>Show toast</Button><Button variant="quiet" onClick={() => setToast('')}>Clear toast</Button></div><Toast message={toast}/></Panel>
      <Panel title="Relative index ramp"><div className="ramp">{['0–20', '20–40', '40–60', '60–80', '80–100'].map((label, i) => <div className={`ramp__step ramp__step--${i + 1}`} key={label}><span>{label}</span></div>)}<div className="ramp__missing">No data</div></div><p>Flagged cells have an asphalt outline as well as a colour.</p></Panel>
      <Panel title="Cell list"><div id="cell-list" tabIndex={-1}><EmptyState>No cells are selected in the style guide.</EmptyState></div></Panel>
    </div>
    <Modal open={modal === 'dialog'} onClose={() => setModal(null)} title="Example dialog"><p>Use Escape or Close to dismiss this dialog.</p><Button>Example control</Button>{' '}</Modal>
    <Modal open={modal === 'drawer'} onClose={() => setModal(null)} title="Example drawer" drawer><p>Use Escape or Close to dismiss this drawer.</p><Button>Example control</Button>{' '}</Modal>
  </main>
}
