// Mini gráfico SVG de NDVI relativo por safra a partir de resumo.json

import { formatNumber } from "./geo.js";
import { t } from "./i18n.js";
import { getZoneColor } from "./map.js";

export function renderNdviChartSvg(resumo) {
  const zones = resumo?.zonas || [];
  if (!zones.length) return "";

  const years = Object.keys(zones[0].ndvi_relativo_por_safra || {}).sort();
  if (!years.length) return "";

  const isUniform = zones.length === 1;
  const delta = Number(resumo.diferenca_minima_zonas ?? 0.05);

  const left = 48;
  const right = 362;
  const width = right - left;
  const xPositions = years.map((_, i) =>
    years.length === 1 ? left + width / 2 : 104 + ((306 - 104) * i) / (years.length - 1)
  );

  if (isUniform) {
    const z = zones[0];
    const values = years.map((y) => Number(z.ndvi_relativo_por_safra[y]));
    const minVal = Math.min(0.9, ...values) - 0.01;
    const maxVal = Math.max(1.1, ...values) + 0.01;
    const spanHalf = Math.max(0.1, maxVal - 1, 1 - minVal);
    const yMid = 60;
    const yScale = 44 / spanHalf; // 0.10 -> 44px
    const toY = (v) => yMid - (v - 1.0) * yScale;

    const bandTop = toY(1.0 + delta);
    const bandBot = toY(1.0 - delta);
    const pointsAttr = values.map((v, i) => `${xPositions[i].toFixed(1)},${toY(v).toFixed(1)}`).join(" ");

    const ariaParts = years.map((y, i) => `${y}: ${formatNumber(values[i], 4)}`).join(", ");
    const dots = values
      .map((v, i) => {
        const cx = xPositions[i].toFixed(1);
        const cy = toY(v).toFixed(1);
        const labelBelow = v < 0.998;
        const labelY = labelBelow ? Number(cy) + 17 : Number(cy) - 11;
        return `
          <circle cx="${cx}" cy="${cy}" r="5" fill="#06130b" stroke="#58cc5a" stroke-width="2.4"/>
          <text x="${cx}" y="${labelY}" fill="#f6f7f1" font-family="JetBrains Mono, monospace" font-size="10.5" font-weight="600" text-anchor="middle">${formatNumber(v, 4)}</text>
          <text x="${cx}" y="118" fill="#c0cfc4" font-family="IBM Plex Sans, sans-serif" font-size="10.5" text-anchor="middle">${t("chart.seasonTick", { year: years[i] })}</text>`;
      })
      .join("");

    return `
      <svg viewBox="0 0 380 124" width="100%" height="124" role="img" aria-label="${t("chart.uniformAria", { parts: ariaParts })}">
        <rect x="${left}" y="${bandTop.toFixed(1)}" width="${width}" height="${(bandBot - bandTop).toFixed(1)}" rx="4" fill="rgba(88, 204, 90, 0.11)"/>
        <line x1="${left}" y1="${bandTop.toFixed(1)}" x2="${right}" y2="${bandTop.toFixed(1)}" stroke="rgba(88, 204, 90, 0.28)" stroke-dasharray="3 3"/>
        <line x1="${left}" y1="${bandBot.toFixed(1)}" x2="${right}" y2="${bandBot.toFixed(1)}" stroke="rgba(88, 204, 90, 0.28)" stroke-dasharray="3 3"/>
        <line x1="${left}" y1="${yMid}" x2="${right}" y2="${yMid}" stroke="rgba(246, 247, 241, 0.35)" stroke-width="1"/>

        <text x="42" y="${(toY(1 + spanHalf) + 3).toFixed(1)}" fill="#96ad9d" font-family="JetBrains Mono, monospace" font-size="9.5" text-anchor="end">${formatNumber(1 + spanHalf, 2)}</text>
        <text x="42" y="${(bandTop + 4).toFixed(1)}" fill="#a2f089" font-family="JetBrains Mono, monospace" font-size="9" text-anchor="end">${formatNumber(1 + delta, 2)}</text>
        <text x="42" y="${yMid + 3}" fill="#f6f7f1" font-family="JetBrains Mono, monospace" font-size="9.5" font-weight="600" text-anchor="end">${formatNumber(1, 2)}</text>
        <text x="42" y="${(bandBot + 3).toFixed(1)}" fill="#a2f089" font-family="JetBrains Mono, monospace" font-size="9" text-anchor="end">${formatNumber(1 - delta, 2)}</text>
        <text x="42" y="${(toY(1 - spanHalf) + 3).toFixed(1)}" fill="#96ad9d" font-family="JetBrains Mono, monospace" font-size="9.5" text-anchor="end">${formatNumber(1 - spanHalf, 2)}</text>

        <text x="${left + width / 2}" y="${(bandTop + 12).toFixed(1)}" fill="#a2f089" font-family="IBM Plex Sans, sans-serif" font-size="9" text-anchor="middle">${t("chart.uniformBand", { delta: formatNumber(delta, 2) })}</text>

        <polyline points="${pointsAttr}" fill="none" stroke="#58cc5a" stroke-width="2.4"/>
        ${dots}
      </svg>`;
  }

  // N >= 2 zonas
  const allVals = zones.flatMap((z) =>
    years.map((y) => Number(z.ndvi_relativo_por_safra?.[y] ?? z.ndvi_relativo_medio ?? 1))
  );
  const maxDev = Math.max(0.1, ...allVals.map((v) => Math.abs(v - 1.0)));
  const spanHalf = Math.ceil((maxDev + 0.01) * 20) / 20; // arredonda para múltiplo de 0.05
  const yMid = 60;
  const yScale = 44 / spanHalf;
  const toY = (v) => yMid - (v - 1.0) * yScale;

  const seriesMarkup = zones
    .map((z) => {
      const zNum = Number(z.zona);
      const col = getZoneColor(zNum, zones.length);
      const vals = years.map((y) => Number(z.ndvi_relativo_por_safra?.[y] ?? z.ndvi_relativo_medio));
      const pts = vals.map((v, i) => `${xPositions[i].toFixed(1)},${toY(v).toFixed(1)}`).join(" ");
      const circles = vals
        .map((v, i) => `<circle cx="${xPositions[i].toFixed(1)}" cy="${toY(v).toFixed(1)}" r="4" fill="${col}"/>`)
        .join("");
      const lastY = toY(vals[vals.length - 1]);
      return `
        <polyline points="${pts}" fill="none" stroke="${col}" stroke-width="2.2"/>
        ${circles}
        <text x="${(xPositions[xPositions.length - 1] + 10).toFixed(1)}" y="${(lastY + 3).toFixed(1)}" fill="${col}" font-family="JetBrains Mono, monospace" font-size="9.5" font-weight="600">Z${zNum}</text>`;
    })
    .join("");

  const xLabels = years
    .map(
      (y, i) =>
        `<text x="${xPositions[i].toFixed(1)}" y="119" fill="#c0cfc4" font-family="IBM Plex Sans, sans-serif" font-size="10.5" text-anchor="middle">${t("chart.seasonTick", { year: y })}</text>`
    )
    .join("");

  return `
    <svg viewBox="0 0 380 124" width="100%" height="124" role="img" aria-label="${t("chart.multiAria", { count: zones.length })}">
      <rect x="${left}" y="${toY(1 + delta).toFixed(1)}" width="${width}" height="${(toY(1 - delta) - toY(1 + delta)).toFixed(1)}" rx="4" fill="rgba(246, 247, 241, 0.04)"/>
      <line x1="${left}" y1="${yMid}" x2="${right}" y2="${yMid}" stroke="rgba(246, 247, 241, 0.3)" stroke-dasharray="3 3"/>

      <text x="42" y="${(toY(1 + spanHalf) + 3).toFixed(1)}" fill="#96ad9d" font-family="JetBrains Mono, monospace" font-size="9.5" text-anchor="end">${formatNumber(1 + spanHalf, 2)}</text>
      <text x="42" y="${yMid + 3}" fill="#f6f7f1" font-family="JetBrains Mono, monospace" font-size="9.5" font-weight="600" text-anchor="end">${formatNumber(1, 2)}</text>
      <text x="42" y="${(toY(1 - spanHalf) + 3).toFixed(1)}" fill="#96ad9d" font-family="JetBrains Mono, monospace" font-size="9.5" text-anchor="end">${formatNumber(1 - spanHalf, 2)}</text>

      ${seriesMarkup}
      ${xLabels}
    </svg>`;
}
