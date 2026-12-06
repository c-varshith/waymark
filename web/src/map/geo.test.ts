import { describe, expect, it } from 'vitest'
import { cellGeo } from './geo'

describe('cell geometry', () => {
  it('uses the cell table centroid when drawing straight-line care access', () => {
    const geo = cellGeo([{ properties: { cell: 'c1', lat: 29.7, lon: -95.4 }, geometry: { coordinates: [[[-95.5, 29.6], [-95.3, 29.6], [-95.3, 29.8], [-95.5, 29.8], [-95.5, 29.6]]] } }])
    expect(geo.get('c1')?.center).toEqual([-95.4, 29.7])
  })
})
