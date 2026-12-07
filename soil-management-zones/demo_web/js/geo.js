// Utilidades geoespaciais e formatação numérica por idioma

import { getLang } from "./i18n.js";

const EARTH_RADIUS_M = 6371008.8; // Raio médio autálico WGS84
const DEG_TO_RAD = Math.PI / 180;

/**
 * Área geodésica em hectares sobre a esfera WGS84 (fórmula de Chamberlain & Duquette).
 * Aceita anel aberto ou fechado de coordenadas [lon, lat].
 */
export function geodesicAreaHa(ring) {
  if (!ring || ring.length < 3) return 0;

  const first = ring[0];
  const last = ring[ring.length - 1];
  const isClosed = first[0] === last[0] && first[1] === last[1];
  const pts = isClosed ? ring.slice(0, -1) : ring;
  const n = pts.length;
  if (n < 3) return 0;

  let total = 0;
  for (let i = 0; i < n; i++) {
    const p1 = pts[i];
    const p2 = pts[(i + 1) % n];
    const p3 = pts[(i + 2) % n];
    total += (p3[0] - p1[0]) * DEG_TO_RAD * Math.sin(p2[1] * DEG_TO_RAD);
  }

  const areaM2 = Math.abs((total * EARTH_RADIUS_M * EARTH_RADIUS_M) / 2);
  return areaM2 / 10000;
}

export function extractPolygonGeometry(geo) {
  if (!geo) return null;
  if (geo.type === "FeatureCollection" && geo.features?.length) {
    return geo.features[0].geometry || null;
  }
  if (geo.type === "Feature") return geo.geometry || null;
  if (geo.type === "Polygon" || geo.type === "MultiPolygon") return geo;
  return null;
}

export function toPolygonFeature(coords) {
  const ring = coords.map(([lon, lat]) => [lon, lat]);
  if (ring.length >= 3) {
    const first = ring[0];
    const last = ring[ring.length - 1];
    if (first[0] !== last[0] || first[1] !== last[1]) {
      ring.push([first[0], first[1]]);
    }
  }
  return {
    type: "Feature",
    properties: {},
    geometry: {
      type: "Polygon",
      coordinates: [ring]
    }
  };
}

export function collectCoords(geojson) {
  const out = [];
  if (!geojson) return out;

  const visitGeom = (geom) => {
    if (!geom) return;
    if (geom.type === "Point") {
      out.push(geom.coordinates);
    } else if (geom.type === "LineString" || geom.type === "MultiPoint") {
      geom.coordinates.forEach((c) => out.push(c));
    } else if (geom.type === "Polygon" || geom.type === "MultiLineString") {
      geom.coordinates.forEach((ring) => ring.forEach((c) => out.push(c)));
    } else if (geom.type === "MultiPolygon") {
      geom.coordinates.forEach((poly) => poly.forEach((ring) => ring.forEach((c) => out.push(c))));
    } else if (geom.type === "GeometryCollection") {
      geom.geometries?.forEach(visitGeom);
    }
  };

  if (geojson.type === "FeatureCollection") {
    geojson.features?.forEach((f) => visitGeom(f.geometry));
  } else if (geojson.type === "Feature") {
    visitGeom(geojson.geometry);
  } else {
    visitGeom(geojson);
  }
  return out;
}

export function formatNumber(val, decimals = 2) {
  const num = Number(val);
  if (!Number.isFinite(num)) return "0";
  const formatted = num.toFixed(decimals);
  return getLang() === "pt-BR" ? formatted.replace(".", ",") : formatted;
}

export function formatHa(val, decimals = 1) {
  return `${formatNumber(val, decimals)} ha`;
}
