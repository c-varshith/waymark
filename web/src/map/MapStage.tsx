import { useEffect, useRef, useState } from 'react'
import 'maplibre-gl/dist/maplibre-gl.css'
import { RiskMap } from './controller'
import type { Hover } from './controller'
import type { LiveState } from '../state/live'
import type { StaticState } from '../state/instance'
import { useReducedMotion } from '../state/instance'
import { summarize } from './risk'
import { formatIndex, formatKm, shortCell } from '../lib/format'
import { Legend } from '../panels/Legend'
import { Button, ErrorState, Skeleton } from '../ui/components'

type Props = { visible: boolean; careView?: boolean; careMatches?: string[] | null; live: LiveState; statics: StaticState; retry: () => void; selected: string | null; flyRequest: { cell: string; n: number } | null; onSelect: (cell: string | null) => void }

export function MapStage({ visible, careView = false, careMatches = null, live, statics, retry, selected, flyRequest, onSelect }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const mapRef = useRef<RiskMap | null>(null)
  const [hover, setHover] = useState<Hover>(null)
  const [plain, setPlain] = useState(false)
  const [notice, setNotice] = useState('')
  const reduced = useReducedMotion()
  const rows = live.live?.rows ?? null
  const selectedCare = rows?.find(row => row.cell === selected)?.care ?? null
  const onSelectRef = useRef(onSelect)
  useEffect(() => { onSelectRef.current = onSelect })
  const rowsRef = useRef(rows)
  useEffect(() => { rowsRef.current = rows })

  useEffect(() => {
    if (!box.current) return
    const m = new RiskMap(box.current, {
      onSelect: cell => onSelectRef.current(cell), onHover: setHover,
      onTilesFailed: () => { setPlain(true); setNotice('Map tiles are not loading, so the plain background is shown.') },
    }, reduced)
    mapRef.current = m
    return () => { m.destroy(); mapRef.current = null }
    // The map is created once; reduced motion is read at creation.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (statics.status !== 'ready' || !mapRef.current) return
    const m = mapRef.current
    void m.setCells(statics.data.collection, statics.data.geo).then(() => { if (rowsRef.current) return m.applyRows(rowsRef.current) })
    void m.setHospitals(statics.data.hospitals)
  }, [statics])

  useEffect(() => { if (rows) void mapRef.current?.applyRows(rows) }, [rows])
  useEffect(() => { void mapRef.current?.setCareView(careView) }, [careView])
  useEffect(() => { void mapRef.current?.setCareMatches(careView ? careMatches : null) }, [careView, careMatches])
  useEffect(() => { void mapRef.current?.setCareLine(careView ? selected : null, selectedCare?.hospital_id ?? null, selectedCare?.hospital_km ?? null) }, [careView, selected, selectedCare, statics])
  const lastFly = useRef(0)
  useEffect(() => {
    const fly = !!flyRequest && flyRequest.cell === selected && flyRequest.n !== lastFly.current
    if (flyRequest) lastFly.current = flyRequest.n
    void mapRef.current?.select(selected, fly)
  }, [selected, flyRequest, statics])
  useEffect(() => { void mapRef.current?.setPlain(plain) }, [plain])
  useEffect(() => { if (visible) requestAnimationFrame(() => mapRef.current?.resize()) }, [visible])

  const sum = rows ? summarize(rows) : null
  const announce = sum ? `${sum.total} cells, ${live.stale ? "flag status unavailable" : sum.flagged + " flagged"}${sum.noData ? `, ${sum.noData} with no data` : ''}` : 'Waiting for the first snapshot'
  const hovered = hover && rows?.find(r => r.cell === hover.cell)
  return (
    <div className="mapstage" hidden={!visible}>
      <div ref={box} className="mapstage__canvas" role="region" aria-label={`Houston risk map. ${announce}. Use the Top cells list to pick a cell with the keyboard.`} />
      <p className="sr-only" role="status" aria-live="polite">{announce}</p>
      <div className="mapstage__tools">
        <Button small icon={plain ? 'layers' : 'plain'} aria-pressed={plain} onClick={() => { setPlain(p => !p); setNotice('') }}>{plain ? 'Show street map' : 'Plain map'}</Button>
      </div>
      <Legend />
      {notice && <p className="mapstage__notice" role="status">{notice}</p>}
      {statics.status === 'loading' && <div className="mapstage__cover"><div className="panel"><div className="panel__body"><Skeleton lines={3} label="Loading map cells" /></div></div></div>}
      {statics.status === 'error' && <div className="mapstage__cover"><ErrorState title="The map cells did not load" message={statics.message} onRetry={retry} /></div>}
      {hover && hovered && <div className="maptip" style={{ left: hover.x + 14, top: hover.y + 14 }} role="presentation">
        <strong className="mono">{shortCell(hover.cell)}</strong>
        <span>Index {formatIndex(hovered.risk_index)}</span><span>Hospital {formatKm(hovered.care?.hospital_km)}</span></div>}
    </div>
  )
}
