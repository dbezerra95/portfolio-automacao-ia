// Palco de mapa MapLibre GL com ESRI World Imagery, desenho de polígono e camadas de resultado

import { collectCoords, extractPolygonGeometry, formatNumber } from "./geo.js";
import { t } from "./i18n.js";

const EMPTY_FC = { type: "FeatureCollection", features: [] };

const ZONE_PALETTE_MULTI = [
  "#e56f52", // Z1
  "#ecc04c", // Z2
  "#62e278", // Z3
  "#5ca4e6", // Z4
  "#c06ce0"  // Z5
];

const MAP_UNIFORM_FILL = "#7ee65c";
const MAP_OUTLINE_HI = "#dffb78";
const MAP_PIN_FILL = "#06130b";
const MAP_PIN_TEXT = "#f6f7f1";

export function getZoneColor(zoneNumber, totalZones) {
  if (totalZones <= 1) return "#58cc5a";
  if (totalZones === 2) return zoneNumber === 1 ? "#e56f52" : "#62e278";
  return ZONE_PALETTE_MULTI[(zoneNumber - 1) % ZONE_PALETTE_MULTI.length];
}

export class DemoMap {
  constructor(containerId, { onDrawClick, onDrawClose, onReady } = {}) {
    this.onDrawClick = onDrawClick;
    this.onDrawClose = onDrawClose;
    this.onReady = onReady;

    this.ready = false;
    this.drawMode = false;
    this.drawClosed = false;
    this.drawCoords = [];
    this.activePopup = null;
    this.activePopupData = null;
    this.pendingAction = null;

    this.map = new window.maplibregl.Map({
      container: containerId,
      style: {
        version: 8,
        glyphs: "https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf",
        sources: {
          esri: {
            type: "raster",
            tiles: [
              "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
            ],
            tileSize: 256,
            maxzoom: 18
          }
        },
        layers: [{ id: "esri-sat", type: "raster", source: "esri" }]
      },
      center: [-47.7795, -17.0327],
      zoom: 14.3,
      attributionControl: false
    });

    this.map.addControl(
      new window.maplibregl.NavigationControl({ showCompass: false }),
      "top-right"
    );
    this.map.addControl(
      new window.maplibregl.ScaleControl({ maxWidth: 110, unit: "metric" }),
      "bottom-right"
    );

    this.map.on("load", () => {
      this._initLayers();
      this.ready = true;
      if (this.pendingAction) {
        const fn = this.pendingAction;
        this.pendingAction = null;
        fn();
      }
      this.onReady?.();
    });
  }

  _runWhenReady(fn) {
    if (this.ready) {
      fn();
    } else {
      this.pendingAction = fn;
    }
  }

  _initLayers() {
    this.map.addSource("zones-src", { type: "geojson", data: EMPTY_FC });
    this.map.addSource("outline-src", { type: "geojson", data: EMPTY_FC });
    this.map.addSource("points-src", { type: "geojson", data: EMPTY_FC });
    this.map.addSource("draw-poly-src", { type: "geojson", data: EMPTY_FC });
    this.map.addSource("draw-line-src", { type: "geojson", data: EMPTY_FC });
    this.map.addSource("draw-verts-src", { type: "geojson", data: EMPTY_FC });

    this.map.addLayer({
      id: "zones-fill",
      type: "fill",
      source: "zones-src",
      paint: {
        "fill-color": ["coalesce", ["get", "cor"], MAP_UNIFORM_FILL],
        "fill-opacity": ["coalesce", ["get", "opacidade"], 0.2]
      }
    });

    this.map.addLayer({
      id: "zones-stroke",
      type: "line",
      source: "zones-src",
      paint: {
        "line-color": ["coalesce", ["get", "borda"], MAP_OUTLINE_HI],
        "line-width": 2.4
      }
    });

    this.map.addLayer({
      id: "outline-line",
      type: "line",
      source: "outline-src",
      paint: {
        "line-color": ["coalesce", ["get", "borda"], MAP_OUTLINE_HI],
        "line-width": 2.6,
        "line-dasharray": [2, 1.5]
      }
    });

    this.map.addLayer({
      id: "draw-fill",
      type: "fill",
      source: "draw-poly-src",
      paint: {
        "fill-color": ["coalesce", ["get", "cor"], MAP_UNIFORM_FILL],
        "fill-opacity": 0.18
      }
    });

    this.map.addLayer({
      id: "draw-stroke",
      type: "line",
      source: "draw-poly-src",
      paint: {
        "line-color": ["coalesce", ["get", "cor"], MAP_OUTLINE_HI],
        "line-width": 2.8,
        "line-dasharray": [3, 2]
      }
    });

    this.map.addLayer({
      id: "draw-guide-line",
      type: "line",
      source: "draw-line-src",
      paint: {
        "line-color": ["coalesce", ["get", "cor"], MAP_OUTLINE_HI],
        "line-width": 2.4,
        "line-dasharray": [2, 2]
      }
    });

    this.map.addLayer({
      id: "draw-verts",
      type: "circle",
      source: "draw-verts-src",
      paint: {
        "circle-radius": ["coalesce", ["get", "radius"], 6],
        "circle-color": MAP_PIN_FILL,
        "circle-stroke-color": ["coalesce", ["get", "cor"], MAP_OUTLINE_HI],
        "circle-stroke-width": 2.5
      }
    });

    this.map.addLayer({
      id: "points-circle",
      type: "circle",
      source: "points-src",
      paint: {
        "circle-radius": 11,
        "circle-color": MAP_PIN_FILL,
        "circle-stroke-color": ["coalesce", ["get", "cor"], MAP_OUTLINE_HI],
        "circle-stroke-width": 2.4
      }
    });

    this.map.addLayer({
      id: "points-label",
      type: "symbol",
      source: "points-src",
      layout: {
        "text-field": ["coalesce", ["get", "label"], ["to-string", ["get", "subamostra"]]],
        "text-font": ["Open Sans Semibold"],
        "text-size": 10.5,
        "text-allow-overlap": true
      },
      paint: {
        "text-color": MAP_PIN_TEXT
      }
    });

    this.map.on("mouseenter", "points-circle", () => {
      this.map.getCanvas().style.cursor = "pointer";
    });

    this.map.on("mouseleave", "points-circle", () => {
      this.map.getCanvas().style.cursor = this.drawMode && !this.drawClosed ? "crosshair" : "";
    });

    this.map.on("click", "points-circle", (e) => {
      const f = e.features?.[0];
      if (!f) return;
      const p = f.properties || {};
      const coords = f.geometry.coordinates;
      this.clearPopup();
      this.activePopupData = { properties: p, coords };
      this.activePopup = new window.maplibregl.Popup({ offset: 14 })
        .setLngLat(coords)
        .setHTML(this._buildPointPopupHtml(p, coords))
        .addTo(this.map);
      this.activePopup.on("close", () => {
        this.activePopup = null;
        this.activePopupData = null;
      });
    });

    this.map.on("click", (e) => {
      if (!this.drawMode || this.drawClosed) return;

      // Fecha ao clicar próximo ao primeiro vértice (>= 3 pontos)
      if (this.drawCoords.length >= 3) {
        const firstPx = this.map.project(this.drawCoords[0]);
        const dx = e.point.x - firstPx.x;
        const dy = e.point.y - firstPx.y;
        if (Math.hypot(dx, dy) <= 14) {
          this.onDrawClose?.();
          return;
        }
      }

      // Evita vértice duplicado no segundo clique de um dblclick
      if (this.drawCoords.length > 0) {
        const lastPx = this.map.project(this.drawCoords[this.drawCoords.length - 1]);
        if (Math.hypot(e.point.x - lastPx.x, e.point.y - lastPx.y) < 4) {
          return;
        }
      }

      this.onDrawClick?.([e.lngLat.lng, e.lngLat.lat]);
    });

    this.map.on("dblclick", (e) => {
      if (!this.drawMode || this.drawClosed) return;
      if (this.drawCoords.length >= 3) {
        e.preventDefault();
        this.onDrawClose?.();
      }
    });
  }

  _buildPointPopupHtml(p, coords) {
    const [lon, lat] = coords;
    const numLabel = p.label || p.subamostra;
    const distLine =
      p.dist_borda !== undefined && p.dist_borda !== null
        ? `<br><span style="color:#96ad9d;">${t("map.popupDistBorder", { dist: formatNumber(p.dist_borda, 1) })}</span>`
        : "";
    const subLine =
      p.subamostra && String(p.subamostra) !== String(numLabel)
        ? t("map.popupSubsample", { sub: p.subamostra })
        : "";
    return `<strong>${t("map.popupPoint", { num: numLabel, zone: p.zona })}${subLine}</strong><br>
      <span class="mono" style="color:#c0cfc4;">${Number(lat).toFixed(5)}, ${Number(lon).toFixed(5)}</span>${distLine}`;
  }

  refreshPopup() {
    if (!this.activePopup || !this.activePopupData) return;
    this.activePopup.setHTML(
      this._buildPointPopupHtml(this.activePopupData.properties, this.activePopupData.coords)
    );
  }

  clearPopup() {
    if (this.activePopup) {
      this.activePopup.remove();
      this.activePopup = null;
    }
    this.activePopupData = null;
  }

  getFitPadding() {
    if (window.innerWidth <= 768) {
      return {
        top: 64,
        left: 32,
        right: 32,
        bottom: Math.round(window.innerHeight * 0.58)
      };
    }
    return { top: 72, left: 64, right: 64, bottom: 72 };
  }

  fitToCoords(coords, instant = false) {
    if (!this.ready || !coords?.length) return;
    const bounds = coords.reduce(
      (b, c) => b.extend(c),
      new window.maplibregl.LngLatBounds(coords[0], coords[0])
    );
    this.map.fitBounds(bounds, {
      padding: this.getFitPadding(),
      duration: instant ? 0 : 450,
      maxZoom: 15.2
    });
  }

  clearLayers() {
    if (!this.ready) return;
    this.map.getSource("zones-src").setData(EMPTY_FC);
    this.map.getSource("outline-src").setData(EMPTY_FC);
    this.map.getSource("points-src").setData(EMPTY_FC);
    this.map.getSource("draw-poly-src").setData(EMPTY_FC);
    this.map.getSource("draw-line-src").setData(EMPTY_FC);
    this.map.getSource("draw-verts-src").setData(EMPTY_FC);
  }

  setDrawMode(enabled, closed = false) {
    this.drawMode = enabled;
    this.drawClosed = closed;
    if (enabled) {
      this.map.doubleClickZoom.disable();
      this.map.getCanvas().style.cursor = closed ? "" : "crosshair";
    } else {
      this.map.doubleClickZoom.enable();
      this.map.getCanvas().style.cursor = "";
    }
  }

  showExampleOutline(example, instant = false) {
    this._runWhenReady(() => {
      this.clearPopup();
      this.setDrawMode(false);
      this.clearLayers();
      const geom = extractPolygonGeometry(example?.poligono);
      if (!geom) return;
      this.map.getSource("zones-src").setData({
        type: "FeatureCollection",
        features: [
          {
            type: "Feature",
            properties: { cor: MAP_UNIFORM_FILL, borda: MAP_OUTLINE_HI, opacidade: 0.12 },
            geometry: geom
          }
        ]
      });
      const coords = collectCoords(geom);
      this.fitToCoords(coords, instant);
    });
  }

  setDrawData(coords, isClosed, isOver, refit = false, instant = false) {
    this.drawCoords = coords;
    this.drawClosed = isClosed;
    this._runWhenReady(() => {
      this.clearPopup();
      this.map.getSource("zones-src").setData(EMPTY_FC);
      this.map.getSource("outline-src").setData(EMPTY_FC);
      this.map.getSource("points-src").setData(EMPTY_FC);

      const color = isOver ? "#ff8e84" : MAP_OUTLINE_HI;
      this.map.getCanvas().style.cursor = this.drawMode && !isClosed ? "crosshair" : "";

      if (coords.length >= 3) {
        const ring = [...coords, coords[0]];
        this.map.getSource("draw-poly-src").setData({
          type: "FeatureCollection",
          features: [
            {
              type: "Feature",
              properties: { cor: color },
              geometry: { type: "Polygon", coordinates: [ring] }
            }
          ]
        });
        this.map.getSource("draw-line-src").setData(EMPTY_FC);
      } else if (coords.length === 2) {
        this.map.getSource("draw-poly-src").setData(EMPTY_FC);
        this.map.getSource("draw-line-src").setData({
          type: "FeatureCollection",
          features: [
            {
              type: "Feature",
              properties: { cor: color },
              geometry: { type: "LineString", coordinates: coords }
            }
          ]
        });
      } else {
        this.map.getSource("draw-poly-src").setData(EMPTY_FC);
        this.map.getSource("draw-line-src").setData(EMPTY_FC);
      }

      this.map.getSource("draw-verts-src").setData({
        type: "FeatureCollection",
        features: coords.map((c, idx) => ({
          type: "Feature",
          properties: {
            cor: idx === 0 && !isClosed && coords.length >= 3 ? MAP_PIN_TEXT : color,
            radius: idx === 0 && !isClosed && coords.length >= 3 ? 7.5 : 5.5
          },
          geometry: { type: "Point", coordinates: c }
        }))
      });

      if (refit && coords.length >= 3) {
        this.fitToCoords(coords, instant);
      }
    });
  }

  showQueueOutline(coords, instant = false) {
    this._runWhenReady(() => {
      this.clearPopup();
      this.setDrawMode(false);
      this.clearLayers();
      if (!coords?.length) return;
      const ring = [...coords, coords[0]];
      const geom = { type: "Polygon", coordinates: [ring] };
      this.map.getSource("zones-src").setData({
        type: "FeatureCollection",
        features: [
          {
            type: "Feature",
            properties: { cor: MAP_UNIFORM_FILL, borda: MAP_OUTLINE_HI, opacidade: 0.14 },
            geometry: geom
          }
        ]
      });
      this.map.getSource("outline-src").setData({
        type: "FeatureCollection",
        features: [{ type: "Feature", properties: { borda: MAP_PIN_TEXT }, geometry: geom }]
      });
      this.fitToCoords(coords, instant);
    });
  }

  showResult(zonasFC, pontosFC, zoneCount, instant = false) {
    this._runWhenReady(() => {
      this.clearPopup();
      this.setDrawMode(false);
      this.clearLayers();

      const styledZones = {
        type: "FeatureCollection",
        features: (zonasFC?.features || []).map((f, i) => {
          const z = Number(f.properties?.zona || i + 1);
          const col = getZoneColor(z, zoneCount);
          return {
            ...f,
            properties: {
              ...(f.properties || {}),
              cor: zoneCount <= 1 ? MAP_UNIFORM_FILL : col,
              borda: zoneCount <= 1 ? MAP_OUTLINE_HI : MAP_PIN_TEXT,
              opacidade: zoneCount <= 1 ? 0.18 : 0.42
            }
          };
        })
      };

      const styledPoints = {
        type: "FeatureCollection",
        features: (pontosFC?.features || []).map((f, idx) => {
          const z = Number(f.properties?.zona || 1);
          const sub = f.properties?.subamostra ?? idx + 1;
          const col = zoneCount <= 1 ? MAP_OUTLINE_HI : getZoneColor(z, zoneCount);
          const label = zoneCount <= 1 ? String(sub) : String(idx + 1);
          return {
            ...f,
            properties: {
              ...(f.properties || {}),
              cor: col,
              label
            }
          };
        })
      };

      this.map.getSource("zones-src").setData(styledZones);
      this.map.getSource("points-src").setData(styledPoints);

      const coords = collectCoords(styledZones);
      if (coords.length) {
        this.fitToCoords(coords, instant);
      }
    });
  }

  showErrorOverlay(errCode, drawCoords, fallbackGeo, instant = false) {
    this._runWhenReady(() => {
      this.clearPopup();
      this.setDrawMode(false);
      this.clearLayers();

      if (errCode === "area_acima_limite" && drawCoords?.length >= 3) {
        const ring = [...drawCoords, drawCoords[0]];
        this.map.getSource("draw-poly-src").setData({
          type: "FeatureCollection",
          features: [
            {
              type: "Feature",
              properties: { cor: "#ff8e84" },
              geometry: { type: "Polygon", coordinates: [ring] }
            }
          ]
        });
        this.map.getSource("draw-verts-src").setData({
          type: "FeatureCollection",
          features: drawCoords.map((c) => ({
            type: "Feature",
            properties: { cor: "#ff8e84", radius: 6 },
            geometry: { type: "Point", coordinates: c }
          }))
        });
        this.fitToCoords(drawCoords, instant);
        return;
      }

      const targetGeom =
        drawCoords?.length >= 3
          ? { type: "Polygon", coordinates: [[...drawCoords, drawCoords[0]]] }
          : extractPolygonGeometry(fallbackGeo);
      if (targetGeom) {
        this.map.getSource("outline-src").setData({
          type: "FeatureCollection",
          features: [
            {
              type: "Feature",
              properties: {
                borda: errCode === "limite_por_hora" ? "#f4cd6d" : "#ff8e84"
              },
              geometry: targetGeom
            }
          ]
        });
        this.fitToCoords(collectCoords(targetGeom), instant);
      }
    });
  }
}
