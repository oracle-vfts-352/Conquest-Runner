import type { TerritoriesResponse } from "../api/types";

export const mockTerritories: TerritoriesResponse = {
  type: "FeatureCollection",
  generatedAt: "2026-12-07T00:00:00Z",

  features: [
    {
      type: "Feature",
      id: "territory-1",

      geometry: {
        type: "Polygon",
        coordinates: [
          [
            [135.195, 34.690],
            [135.196, 34.690],
            [135.196, 34.691],
            [135.195, 34.691],
            [135.195, 34.690],
          ],
        ],
      },

      properties: {
        id: "territory-1",
        isMine: true,
        colorIndex: 0,
        areaM2: 12500,
        updatedAt: "2026-12-07T00:00:00Z",
      },
    },

    {
      type: "Feature",
      id: "territory-2",

      geometry: {
        type: "Polygon",
        coordinates: [
          [
            [135.197, 34.690],
            [135.198, 34.690],
            [135.198, 34.691],
            [135.197, 34.691],
            [135.197, 34.690],
          ],
        ],
      },

      properties: {
        id: "territory-2",
        isMine: false,
        colorIndex: 1,
        areaM2: 8500,
        updatedAt: "2026-12-07T00:00:00Z",
      },
    },
  ],
};