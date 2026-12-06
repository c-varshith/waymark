import { useEffect, useMemo, useState } from 'react'
import './styles/tokens.css'
import './styles/base.css'
import './styles/ui.css'
import './styles/shell.css'
import { liveStore, useLive, useRoute, useStatics } from './state/instance'
import { makeHash, VIEWS } from './lib/hash'
import { Wordmark } from './ui/Logo'
import { Icon } from './ui/icons'
import type { IconName } from './ui/icons'
import { setDemoRole } from './api/client'
import type { DemoRole } from './api/client'
import { ToastProvider } from './ui/components'
import { StatusBar } from './panels/StatusBar'
import { Banners } from './panels/Banners'
import { MapStage } from './map/MapStage'
import { Placeholder } from './views/Placeholder'
import { CarePlanner } from './views/CarePlanner'
import { CellInspector } from './views/CellInspector'
import { ChangeFeed } from './views/ChangeFeed'
import { ReplayClock } from './views/ReplayClock'
import { useScenario } from './state/scenario'
import { AboutView, ReportView } from './views/FactsViews'
import Styleguide from './views/Styleguide'
import { ActionsView, PublicLedgerView } from './views/ActionsView'

const NAV: Record<(typeof VIEWS)[number], { label: string; icon: IconName }> = {
  map: { label: 'Map', icon: 'map' }, care: { label: 'Care', icon: 'hospital' }, actions: { label: 'Actions', icon: 'clipboard' },
  ledger: { label: 'Ledger', icon: 'ledger' }, about: { label: 'About', icon: 'book' },
}

function Shell({ role, onRoleChange }: { role: DemoRole; onRoleChange: (role: DemoRole) => void }) {
  const live = useLive()
  const { route, go } = useRoute()
  const [statics, retry] = useStatics()
  const [fly, setFly] = useState<{ cell: string; n: number } | null>(null)
  const [careMatches, setCareMatches] = useState<string[] | null>(null)
  const [replayOpen, setReplayOpen] = useState(false)
  const scenario = useScenario(replayOpen || Boolean(route.at) || route.view === 'care', route.at ?? null)
  useEffect(() => { liveStore.start(); return () => liveStore.stop() }, [])
  useEffect(() => {
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape' && route.cell && !document.querySelector('[role=dialog]')) go(route.view, null) }
    addEventListener('keydown', esc); return () => removeEventListener('keydown', esc)
  }, [route, go])
  const view = (VIEWS as readonly string[]).includes(route.view) ? route.view : 'map'
  const navViews = role === 'authority' ? VIEWS : VIEWS.filter(v => v !== 'actions')
  const activeView = role === 'public' && view === 'actions' ? 'map' : view
  const showMap = activeView === 'map' || activeView === 'care'
  const snapshot = useMemo(() => {
    if (!live.stale || !live.live) return live.live
    return { ...live.live, rows: live.live.rows.map(row => ({
      ...row, flagged: null, care: row.care ? { ...row.care, flagged: null, care_gap: null, priority: null } : null
    })) }
  }, [live.live, live.stale])
  const displayLive = route.at ? { ...live, live: live.replay, mode: 'scenario', weather: live.replay?.scores.weather ?? { source: 'scenario_replay', is_live: false, stale: false, age_seconds: null }, stale: false, error: null } : { ...live, live: snapshot }
  const rows = displayLive.live?.rows ?? []
  const select = (cell: string | null) => go(view, cell)
  const selectFromList = (cell: string | null) => { go(view, cell); setFly(cell ? { cell, n: Date.now() } : null) }
  const selectReplayHour = (at: string) => { setReplayOpen(true); go(view, route.cell, at) }
  const peakReplay = () => {
    const peak = scenario.presets.find(preset => preset.id === 'peak_flagged')
    if (peak) selectReplayHour(peak.hour_utc)
    else setReplayOpen(true)
  }
  const skip = (id: string) => (e: React.MouseEvent) => { e.preventDefault(); document.getElementById(id)?.focus() }

  return <div className="app">
    <nav className="skip-links" aria-label="Skip links"><a href="#main-content" onClick={skip('main-content')}>Skip to main content</a>{showMap && <a href="#cell-list" onClick={skip('cell-list')}>Skip to cell list</a>}</nav>
    <header className="topbar on-dark">
      <div className="topbar__sign"><a className="topbar__brand" href="#/map" aria-label="WAYMARK home"><Wordmark /></a>
        <p className="topbar__tag">Houston road-risk and care-access planning view</p>
        <div className="demo-role">
          <div className="demo-role__switch" role="group" aria-label="Demo role">
            <button type="button" aria-pressed={role === 'public'} onClick={() => onRoleChange('public')}>Public</button>
            <button type="button" aria-pressed={role === 'authority'} onClick={() => onRoleChange('authority')}>Authority</button>
          </div>
          <span>This is a demo switch, not authentication.</span>
        </div>
      </div>
    </header>
    <StatusBar state={displayLive} scenarioAt={route.at ?? null} />
    <nav className="rail on-dark" aria-label="Primary">
      {navViews.map(v => <a key={v} href={makeHash({ view: v, cell: (v === 'actions' || v === 'ledger') ? null : route.cell, at: (v === 'actions' || v === 'ledger') ? null : route.at })} className="rail__item" aria-current={activeView === v ? 'page' : undefined}><Icon name={NAV[v].icon} size={22} /><span>{NAV[v].label}</span></a>)}
    </nav>
    <main id="main-content" tabIndex={-1} className="main">
      <div className="banners"><Banners state={displayLive} /></div>
      <div className={`stage${activeView === 'map' ? '' : activeView === 'care' ? ' stage--care' : ' stage--hidden'}${route.at ? ' stage--scenario' : ''}`}>
        <MapStage visible={showMap} careView={activeView === 'care'} careMatches={careMatches} live={displayLive} statics={statics} retry={retry} selected={route.cell} flyRequest={fly} onSelect={select} />
        {activeView === 'map' && <aside className="side" aria-label="Cell details">
          <CellInspector rows={rows} selected={route.cell} snapshotId={displayLive.live?.scores.snapshot_id ?? null} d75={displayLive.live?.care.d75_km ?? null} at={route.at ?? null}
            isAuthority={role === 'authority'} onSelect={selectFromList} onCreateAction={cell => go('actions', cell, null)} />
        </aside>}
        {activeView === 'care' && <CarePlanner rows={rows} selected={route.cell}
          snapshotId={displayLive.live?.scores.snapshot_id ?? null} d75={displayLive.live?.care.d75_km ?? null} threshold={displayLive.live?.scores.threshold ?? displayLive.live?.care.threshold ?? null}
          hospitalCount={statics.status === 'ready' ? statics.data.hospitals.length : null} stale={displayLive.stale} isAuthority={role === 'authority'} at={route.at ?? null} peakReplayAvailable={scenario.presets.some(preset => preset.id === 'peak_flagged')}
          onSelect={selectFromList} onCreateAction={cell => go('actions', cell, null)} onFilteredCells={setCareMatches} onPeakReplay={peakReplay} />}
      </div>
      {(activeView === 'map' || activeView === 'care') && <ReplayClock at={route.at ?? null} profile={scenario.profile} presets={scenario.presets} profileLoading={scenario.profileLoading} profileError={scenario.profileError}
        replayLoading={scenario.replayLoading} replayError={scenario.replayError} replay={live.replay} onOpen={() => setReplayOpen(true)} onSelectHour={selectReplayHour}
        onBackToLive={() => { go(view, route.cell, null); setReplayOpen(false) }} onRetryProfile={scenario.retryProfile} onRetryReplay={scenario.retryReplay} />}
      {activeView === 'map' && <ChangeFeed state={displayLive} feedState={live} onSelect={selectFromList} />}
      {activeView === 'actions' && <ActionsView isAuthority={role === 'authority'} cell={route.cell} rows={live.stale ? [] : live.live?.rows ?? []} />}
      {activeView === 'ledger' && <PublicLedgerView />}
      {activeView === 'about' && <AboutView />}
      {activeView !== 'about' && activeView !== 'map' && activeView !== 'care' && activeView !== 'actions' && activeView !== 'ledger' && <Placeholder view={activeView} />}
      <footer className="foot">Relative index 0 to 100, not a probability. Planning view, not dispatch. Distances are straight-line. Houston only.</footer>
    </main>
  </div>
}

export default function App() {
  const [hash, setHash] = useState(location.hash)
  const [role, setRole] = useState<DemoRole>('public')
  const changeRole = (next: DemoRole) => { setRole(next); setDemoRole(next) }
  useEffect(() => { const f = () => setHash(location.hash); addEventListener('hashchange', f); return () => removeEventListener('hashchange', f) }, [])
  const report = /^#\/report\/([^/?#]+)(?:\?(.*))?$/.exec(hash)
  if (hash === '#/landing') return null
  if (report) return <ReportView key={hash} cell={report[1]} at={new URLSearchParams(report[2]).get('at')}/>
  return <ToastProvider>{hash === '#/styleguide' ? <Styleguide /> : <Shell role={role} onRoleChange={changeRole} />}</ToastProvider>
}
