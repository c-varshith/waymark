import { useState } from 'react'
import { RISK_CLASSES } from '../map/risk'
import { Icon } from '../ui/icons'

export function Legend() {
  const [open, setOpen] = useState(() => !matchMedia('(max-width: 639px)').matches)
  return <section className="legend" aria-label="Map legend">
    <button type="button" className="legend__toggle" aria-expanded={open} aria-controls="legend-list" onClick={() => setOpen(o => !o)}>Relative index, 0 to 100<Icon name="chevron" /></button>
    {open && <ul className="legend__list" id="legend-list">
      {RISK_CLASSES.map(c => <li key={c.id}><i className="swatch" style={{ background: c.color }} />{c.range}</li>)}
      <li><i className="swatch swatch--flagged" />Flagged, 95 or more</li>
      <li><i className="swatch swatch--gap" />Farther than most from a hospital</li>
      <li><i className="swatch swatch--nodata" />No data</li>
    </ul>}
  </section>
}
