export type PlayerMeResponse = {
  currentAreaM2: number;
  territoryUpdatedAt: string | null;
};

export type ApiState<T> =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "success"; data: T }
  | { status: "empty" }
  | { status: "auth_error" }
  | { status: "network_error" }
  | { status: "api_error"; message: string };

// Territory API types

export type Position = [number, number];

export type TerritoryGeometry =
  | {
      type: "Polygon";
      coordinates: Position[][];
    }
  | {
      type: "MultiPolygon";
      coordinates: Position[][][];
    };

export type TerritoryProperties = {
  id: string;
  isMine: boolean;
  colorIndex: number;
  areaM2: number;
  updatedAt: string;
};

export type TerritoryFeature = {
  type: "Feature";
  id: string;
  geometry: TerritoryGeometry;
  properties: TerritoryProperties;
};

export type TerritoriesResponse = {
  type: "FeatureCollection";
  generatedAt: string;
  features: TerritoryFeature[];
};