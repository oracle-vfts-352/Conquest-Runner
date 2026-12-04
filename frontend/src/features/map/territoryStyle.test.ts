import { describe, expect, it } from 'vitest'
import type { TerritoryFeatureCollection } from './mapTypes'
import { getTerritoryColors, styleTerritoryCollection } from './territoryStyle'

const collection: TerritoryFeatureCollection = {
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature',
      id: 'public-opaque-id',
      properties: {
        id: 'public-opaque-id',
        isMine: false,
        colorIndex: 7,
        areaM2: 1234,
        updatedAt: '2026-12-04T00:00:00Z',
      },
      geometry: {
        type: 'Polygon',
        coordinates: [[[135, 34], [135.1, 34], [135.1, 34.1], [135, 34]]],
      },
    },
  ],
}

describe('territory colors', () => {
  it('uses the dedicated current-player color regardless of colorIndex', () => {
    expect(getTerritoryColors({ isMine: true, colorIndex: 9 })).toEqual({
      fillColor: '#0f766e',
      outlineColor: '#115e59',
    })
  })

  it('uses the palette index for another owner', () => {
    expect(getTerritoryColors({ isMine: false, colorIndex: 7 })).toEqual({
      fillColor: '#3b82f6',
      outlineColor: '#1d4ed8',
    })
  })

  it('falls back safely for an invalid palette index', () => {
    expect(getTerritoryColors({ isMine: false, colorIndex: 12 })).toEqual({
      fillColor: '#ef4444',
      outlineColor: '#b91c1c',
    })
  })

  it('adds derived drawing colors without changing API properties', () => {
    const styled = styleTerritoryCollection(collection)
    expect(styled.features[0].properties).toEqual({
      ...collection.features[0].properties,
      fillColor: '#3b82f6',
      outlineColor: '#1d4ed8',
    })
    expect(collection.features[0].properties).not.toHaveProperty('fillColor')
    expect(styled.features[0].id).toBe('public-opaque-id')
  })
})
