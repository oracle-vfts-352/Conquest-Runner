import type {
  FeatureCollection,
  MultiPolygon,
  Polygon,
} from 'geojson'
import type { TerritoryFeatureCollection, TerritoryProperties } from './mapTypes'

export type TerritoryColors = {
  fillColor: string
  outlineColor: string
}

export type StyledTerritoryProperties = TerritoryProperties & TerritoryColors
export type StyledTerritoryFeatureCollection = FeatureCollection<
  Polygon | MultiPolygon,
  StyledTerritoryProperties
>

const OWN_TERRITORY_COLORS: TerritoryColors = {
  fillColor: '#0f766e',
  outlineColor: '#115e59',
}

const OTHER_TERRITORY_PALETTE: TerritoryColors[] = [
  { fillColor: '#ef4444', outlineColor: '#b91c1c' },
  { fillColor: '#f97316', outlineColor: '#c2410c' },
  { fillColor: '#eab308', outlineColor: '#a16207' },
  { fillColor: '#84cc16', outlineColor: '#4d7c0f' },
  { fillColor: '#22c55e', outlineColor: '#15803d' },
  { fillColor: '#14b8a6', outlineColor: '#0f766e' },
  { fillColor: '#06b6d4', outlineColor: '#0e7490' },
  { fillColor: '#3b82f6', outlineColor: '#1d4ed8' },
  { fillColor: '#6366f1', outlineColor: '#4338ca' },
  { fillColor: '#a855f7', outlineColor: '#7e22ce' },
  { fillColor: '#d946ef', outlineColor: '#a21caf' },
  { fillColor: '#f43f5e', outlineColor: '#be123c' },
]

export function getTerritoryColors(
  properties: Pick<TerritoryProperties, 'isMine' | 'colorIndex'>,
): TerritoryColors {
  if (properties.isMine) {
    return OWN_TERRITORY_COLORS
  }

  const index = properties.colorIndex
  if (!Number.isInteger(index) || index < 0 || index >= OTHER_TERRITORY_PALETTE.length) {
    return OTHER_TERRITORY_PALETTE[0]
  }

  return OTHER_TERRITORY_PALETTE[index]
}

export function styleTerritoryCollection(
  territories: TerritoryFeatureCollection,
): StyledTerritoryFeatureCollection {
  return {
    ...territories,
    features: territories.features.map((feature) => ({
      ...feature,
      properties: {
        ...feature.properties,
        ...getTerritoryColors(feature.properties),
      },
    })),
  }
}
