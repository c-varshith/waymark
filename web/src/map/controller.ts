import * as maplibregl from 'maplibre-gl'
import maplibreWorkerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import type { GeoJSONSource, MapGeoJSONFeature } from 'maplibre-gl'
import type { Hospital } from '../api/contracts'
import { diffPaint, RISK_CLASSES } from './risk'
import type { CellPaint } from './risk'
import type { JoinedRow } from '../state/live'
import { allBounds } from './geo'
import type { CellGeo } from './geo'

export const ATTRIBUTION = '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> contributors. Weather by <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo</a>'
const COLORS = { asphalt: '#1E2327', yellow: '#F5B700', green: '#0B6B50', concrete: '#F4F5F3', nodata: '#C9CCC6' }
const SRC = 'cells'
maplibregl.setWorkerUrl(maplibreWorkerUrl)
const state = (name: string) => ['boolean', ['feature-state', name], false] as maplibregl.ExpressionSpecification

export type Hover = { cell: string; x: number; y: number } | null
export type Handlers = { onSelect: (cell: string | null) => void; onHover: (hover: Hover) => void; onTilesFailed: () => void }

/** Hatch pattern for cells without data, drawn once into the style. */
function hatch(): { width: number; height: number; data: Uint8ClampedArray } {
  const size = 12; const data = new Uint8ClampedArray(size * size * 4)
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    const stripe = (x + y) % 6 < 2
    const o = (y * size + x) * 4
    const [r, g, b] = stripe ? [138, 144, 140] : [201, 204, 198]
    data[o] = r; data[o + 1] = g; data[o + 2] = b; data[o + 3] = 255
  }
  return { width: size, height: size, data }
}

/** One MapLibre instance for the whole app. React only tells it what to show. */
export class RiskMap {
  readonly map: maplibregl.Map
  private painted = new Map<string, CellPaint>()
  private selected: string | null = null
  private hovered: string | null = null
  private tileErrors = 0
  private ready: Promise<void>
  private geo = new Map<string, CellGeo>()
  private hospitalById = new Map<string, Hospital>()
  private careMatches = new Set<string>()
  private careFilterActive = false
  private plain = false
  private fitted = false
  private firstPaintPending = false
  lastApplyMs: number | null = null

  private handlers: Handlers
  constructor(container: HTMLElement, handlers: Handlers, reduceMotion: boolean) {
    this.handlers = handlers
    this.map = new maplibregl.Map({
      container, center: [-95.37, 29.76], zoom: 10, minZoom: 8, maxZoom: 17, attributionControl: false, dragRotate: false, pitchWithRotate: false,
      style: { version: 8, sources: { osm: { type: 'raster', tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'], tileSize: 256, maxzoom: 19 } },
        layers: [{ id: 'bg', type: 'background', paint: { 'background-color': COLORS.concrete } }, { id: 'osm', type: 'raster', source: 'osm', paint: { 'raster-saturation': -.35, 'raster-opacity': .85 } }] },
    })
    this.map.touchZoomRotate.disableRotation()
    this.map.addControl(new maplibregl.AttributionControl({ compact: false, customAttribution: ATTRIBUTION }), 'bottom-right')
    this.map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    this.map.addControl(new maplibregl.ScaleControl({ unit: 'metric' }), 'bottom-left')
    this.ready = new Promise(resolve => this.map.once('load', () => { this.setup(reduceMotion); resolve() }))
    this.map.on('error', e => {
      const src = (e as unknown as { sourceId?: string }).sourceId
      if (src === 'osm' && ++this.tileErrors >= 3 && !this.plain) this.handlers.onTilesFailed()
    })
  }

  private setup(reduceMotion: boolean) {
    const m = this.map
    m.addImage('hatch', hatch(), { pixelRatio: 2 })
    m.addSource(SRC, { type: 'geojson', data: { type: 'FeatureCollection', features: [] }, promoteId: 'cell' })
    m.addSource('hospitals', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
    m.addSource('care-line', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
    const step: unknown[] = ['step', ['coalesce', ['feature-state', 'risk'], -1], 'rgba(0,0,0,0)', 0, RISK_CLASSES[0].color]
    for (const c of RISK_CLASSES.slice(1)) step.push(c.min, c.color)
    const dur = reduceMotion ? 0 : 400
    const careOpacity: maplibregl.ExpressionSpecification = ['case', ['==', ['feature-state', 'careMatch'], false], .14, .84]
    m.addLayer({ id: 'cells-nodata', type: 'fill', source: SRC, paint: { 'fill-pattern': 'hatch', 'fill-opacity': ['case', ['==', ['feature-state', 'careMatch'], false], .14, .85] } })
    m.addLayer({ id: 'cells-fill', type: 'fill', source: SRC, paint: { 'fill-color': step as unknown as maplibregl.ExpressionSpecification, 'fill-opacity': careOpacity, 'fill-color-transition': { duration: dur, delay: 0 } } })
    m.addLayer({ id: 'cells-line', type: 'line', source: SRC, paint: { 'line-color': COLORS.asphalt, 'line-opacity': .18, 'line-width': .5 } })
    m.addLayer({ id: 'cells-gap', type: 'line', source: SRC, paint: { 'line-color': COLORS.green, 'line-width': ['case', state('gap'), 3, 0], 'line-dasharray': [2, 1.5] } })
    m.addLayer({ id: 'cells-flagged', type: 'line', source: SRC, paint: { 'line-color': COLORS.asphalt, 'line-width': ['case', state('flagged'), 2.5, 0] } })
    m.addLayer({ id: 'cells-hover', type: 'line', source: SRC, paint: { 'line-color': COLORS.asphalt, 'line-width': ['case', state('hover'), 2, 0], 'line-opacity': .7 } })
    m.addLayer({ id: 'cells-selected', type: 'line', source: SRC, paint: { 'line-color': COLORS.yellow, 'line-width': ['case', state('selected'), 5, 0] } })
    m.addLayer({ id: 'care-line', type: 'line', source: 'care-line', paint: { 'line-color': '#315C78', 'line-width': 2, 'line-dasharray': [2, 1.5] } })
    m.addLayer({ id: 'care-line-label', type: 'symbol', source: 'care-line', layout: { 'symbol-placement': 'line-center', 'text-field': ['get', 'label'], 'text-size': 12, 'text-font': ['Open Sans Bold', 'Arial Unicode MS Regular'], 'text-offset': [0, -1] }, paint: { 'text-color': '#1E2327', 'text-halo-color': '#F4F5F3', 'text-halo-width': 2 } })
    m.addLayer({ id: 'hospitals', type: 'circle', source: 'hospitals', paint: {
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 9, 4, 14, 8], 'circle-stroke-width': 2.5, 'circle-stroke-color': COLORS.green,
      'circle-color': ['case', ['==', ['get', 'emergency'], 'yes'], COLORS.green, COLORS.concrete] } })
    m.on('mousemove', 'cells-fill', e => {
      const f = e.features?.[0] as MapGeoJSONFeature | undefined
      const id = f?.properties?.cell as string | undefined
      m.getCanvas().style.cursor = id ? 'pointer' : ''
      this.setHover(id ?? null)
      this.handlers.onHover(id ? { cell: id, x: e.point.x, y: e.point.y } : null)
    })
    m.on('mouseleave', 'cells-fill', () => { m.getCanvas().style.cursor = ''; this.setHover(null); this.handlers.onHover(null) })
    m.on('click', e => {
      const hit = m.queryRenderedFeatures(e.point, { layers: ['cells-fill'] })[0]
      this.handlers.onSelect((hit?.properties?.cell as string | undefined) ?? null)
    })
  }

  private setHover(id: string | null) {
    if (id === this.hovered) return
    if (this.hovered) this.map.setFeatureState({ source: SRC, id: this.hovered }, { hover: false })
    if (id) this.map.setFeatureState({ source: SRC, id }, { hover: true })
    this.hovered = id
  }

  async setCells(collection: unknown, geo: Map<string, CellGeo>) {
    await this.ready
    this.geo = geo
    ;(this.map.getSource(SRC) as GeoJSONSource).setData(collection as Parameters<GeoJSONSource['setData']>[0])
    this.painted = new Map()
    if (!this.fitted) { const b = allBounds(geo); if (b) { this.map.fitBounds([[b[0], b[1]], [b[2], b[3]]], { padding: 40, duration: 0 }); this.fitted = true } }
  }
  async setHospitals(list: Hospital[]) {
    await this.ready
    this.hospitalById = new Map(list.map(h => [h.id, h]))
    const features = list.map(h => ({ type: 'Feature' as const, properties: { id: h.id, name: h.name, emergency: h.emergency }, geometry: { type: 'Point' as const, coordinates: [h.lon, h.lat] } }))
    ;(this.map.getSource('hospitals') as GeoJSONSource).setData({ type: 'FeatureCollection', features })
  }
  async setCareView(enabled: boolean) {
    await this.ready
    if (!enabled) await this.setCareMatches(null)
    this.careFilterActive = enabled
    const radius = enabled ? ['interpolate', ['linear'], ['zoom'], 9, 6, 14, 11] : ['interpolate', ['linear'], ['zoom'], 9, 4, 14, 8]
    this.map.setPaintProperty('hospitals', 'circle-radius', radius as maplibregl.ExpressionSpecification)
  }
  async setCareMatches(cells: string[] | null) {
    await this.ready
    if (this.careFilterActive) {
      const next = new Set(cells ?? this.geo.keys())
      for (const id of this.geo.keys()) if (this.careMatches.has(id) !== next.has(id)) this.map.setFeatureState({ source: SRC, id }, { careMatch: next.has(id) })
      this.careMatches = next
    }
  }
  async setCareLine(cell: string | null, hospitalId: string | null, distanceKm: number | null) {
    await this.ready
    const source = this.map.getSource('care-line') as GeoJSONSource | undefined
    if (!source) return
    const cellCenter = cell ? this.geo.get(cell)?.center : null
    const hospital = hospitalId ? this.hospitalById.get(hospitalId) : null
    const data = cellCenter && hospital ? {
      type: 'FeatureCollection' as const,
      features: [{ type: 'Feature' as const, properties: { label: distanceKm == null ? 'Straight-line distance' : `Straight-line distance · ${distanceKm.toFixed(1)} km` }, geometry: { type: 'LineString' as const, coordinates: [cellCenter, [hospital.lon, hospital.lat]] } }],
    } : { type: 'FeatureCollection' as const, features: [] }
    source.setData(data)
  }
  /** Writes feature-state only for cells whose value changed. Returns the elapsed ms. */
  async applyRows(rows: JoinedRow[]) {
    await this.ready
    if (!this.map.getSource(SRC) || this.geo.size === 0) return null
    const t0 = performance.now()
    const { changed, next } = diffPaint(this.painted, rows)
    for (const [id, p] of changed) this.map.setFeatureState({ source: SRC, id }, { risk: p.risk, flagged: p.flagged, gap: p.gap })
    if (rows.length && !this.firstPaintPending && !performance.getEntriesByName('waymark-first-scored-map').length) {
      this.firstPaintPending = true
      const rendered = () => {
        if (!this.map.queryRenderedFeatures({ layers: ['cells-fill'] }).length) return
        performance.mark('waymark-first-scored-map')
        this.map.off('render', rendered)
      }
      this.map.on('render', rendered)
    }
    this.painted = next
    this.lastApplyMs = performance.now() - t0
    console.debug(`[waymark] applied snapshot: ${changed.length} of ${rows.length} cells changed in ${this.lastApplyMs.toFixed(1)} ms`)
    return { changed: changed.length, ms: this.lastApplyMs }
  }
  async select(cell: string | null, fly = false) {
    await this.ready
    if (this.selected) this.map.setFeatureState({ source: SRC, id: this.selected }, { selected: false })
    this.selected = cell
    if (cell) {
      this.map.setFeatureState({ source: SRC, id: cell }, { selected: true })
      const g = this.geo.get(cell)
      if (g && fly) this.map.easeTo({ center: g.center, zoom: Math.max(this.map.getZoom(), 13), duration: matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 500 })
    }
  }
  async setPlain(plain: boolean) {
    await this.ready
    this.plain = plain
    this.map.setLayoutProperty('osm', 'visibility', plain ? 'none' : 'visible')
    if (!plain) this.tileErrors = 0
  }
  resize() { this.map.resize() }
  destroy() { this.map.remove() }
}
