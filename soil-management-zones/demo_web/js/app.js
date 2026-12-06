// Controlador principal da demo pública de zonas de manejo (DBC Tech)

import { ApiError, fetchExampleResult, fetchExamples, pollJob, submitJob } from "./api.js";
import { renderNdviChartSvg } from "./chart.js";
import { collectCoords, formatHa, formatNumber, geodesicAreaHa, toPolygonFeature } from "./geo.js";
import { icon } from "./icons.js";
import { DemoMap, getZoneColor } from "./map.js";

const MAX_AREA_HA = 200;
const DBC_CONTACT_URL = "https://dbctech.com.br";

const QUEUE_STEPS = [
  {
    key: "buscar_imagens",
    num: 1,
    title: "Buscar imagens do satélite",
    sub: "Cenas Sentinel-2 L2A das últimas 3 safras, com até 20% de nuvem sobre o contorno."
  },
  {
    key: "calcular_safras",
    num: 2,
    title: "Calcular vigor por safra",
    sub: "Calculando NDVI relativo (comparação de cada ponto com a mediana do talhão)."
  },
  {
    key: "persistencia",
    num: 3,
    title: "Verificar persistência",
    sub: "Confere se há diferença acima de 0,05 em pelo menos 2 das 3 safras."
  },
  {
    key: "pontos",
    num: 4,
    title: "Posicionar pontos de coleta",
    sub: "Distribui 10 subamostras por zona, mantendo 20 m livres da borda."
  }
];

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function formatDateBr(isoDate) {
  if (!isoDate || typeof isoDate !== "string") return "";
  const parts = isoDate.split("-");
  if (parts.length !== 3) return isoDate;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

function formatDurationPt(seconds) {
  const s = Math.max(0, Math.round(Number(seconds) || 0));
  if (s >= 60) {
    const mins = Math.floor(s / 60);
    const rem = s % 60;
    return rem ? `~${mins} min ${rem} s` : `~${mins} min`;
  }
  return `~${s} s`;
}

function formatRetryTime(seconds) {
  const s = Math.max(1, Math.round(Number(seconds) || 60));
  if (s >= 120) {
    return `${Math.ceil(s / 60)} min`;
  }
  if (s >= 60) {
    return "1 min";
  }
  return `${s} s`;
}

function describeExample(ex) {
  if (ex.zonas === 1) {
    return {
      variability: "Talhão uniforme",
      desc: "Saída real de 3 safras de soja. Mostra quando dividir o pivô não traz ganho prático."
    };
  }
  if (ex.zonas === 2) {
    return {
      variability: "Variabilidade moderada",
      desc: "Pivô real com duas faixas persistentes de vigor ao longo de 3 safras."
    };
  }
  return {
    variability: "Alta variabilidade",
    desc: `Pivô real com ${ex.zonas} zonas persistentes de vigor e ${ex.zonas} amostras compostas.`
  };
}

function zoneTierLabel(zoneIndex, totalZones) {
  if (totalZones === 2) return zoneIndex === 1 ? "Baixo" : "Alto";
  if (totalZones === 3) {
    if (zoneIndex === 1) return "Baixo";
    if (zoneIndex === 2) return "Médio";
    return "Alto";
  }
  return "";
}

async function bootstrap() {
  const urlParams = new URLSearchParams(window.location.search);
  const isMock = urlParams.get("mock") === "1";

  if (isMock) {
    const { installMockFetch } = await import("../dev/mock-fetch.js");
    installMockFetch(urlParams);
  }

  const state = {
    view: "home",
    examples: [],
    activeExample: null,
    drawCoords: [],
    drawClosed: false,
    lastSubmittedCoords: [],
    lastResult: null,
    lastResultSource: "example", // "example" | "job"
    pollController: null,
    modalImages: [],
    modalActiveIdx: 0
  };

  const els = {
    hud: document.getElementById("mapHudTop"),
    drawToolbar: document.getElementById("drawToolbar"),
    scanBadge: document.getElementById("mapScanBadge"),
    scanText: document.getElementById("mapScanText"),
    mapLegend: document.getElementById("mapLegend"),
    sidePanel: document.getElementById("sidePanel"),
    sheetHandle: document.getElementById("sheetHandle"),
    panelBody: document.getElementById("panelBody"),
    btnBackHome: document.getElementById("btnBackHome"),
    exampleList: document.getElementById("exampleList"),
    btnStartDraw: document.getElementById("btnStartDraw"),
    btnClosePoly: document.getElementById("btnClosePoly"),
    btnUndoVertex: document.getElementById("btnUndoVertex"),
    btnResetDraw: document.getElementById("btnResetDraw"),
    drawMeterCard: document.getElementById("drawMeterCard"),
    drawAreaVal: document.getElementById("drawAreaVal"),
    drawVerticesCount: document.getElementById("drawVerticesCount"),
    drawMeterFill: document.getElementById("drawMeterFill"),
    drawStatusMsg: document.getElementById("drawStatusMsg"),
    btnGenerateZones: document.getElementById("btnGenerateZones"),
    queuePosLabel: document.getElementById("queuePosLabel"),
    queuePosText: document.getElementById("queuePosText"),
    queueEtaText: document.getElementById("queueEtaText"),
    queueProgressTrack: document.getElementById("queueProgressTrack"),
    queueProgressFill: document.getElementById("queueProgressFill"),
    queueMetaText: document.getElementById("queueMetaText"),
    queueStepsCount: document.getElementById("queueStepsCount"),
    pipelineList: document.getElementById("pipelineList"),
    btnCancelQueue: document.getElementById("btnCancelQueue"),
    viewResult: document.getElementById("view-result"),
    viewError: document.getElementById("view-error"),
    modal: document.getElementById("mapPreviewModal"),
    modalTitle: document.getElementById("mapPreviewTitle"),
    modalSubtitle: document.getElementById("mapPreviewSubtitle"),
    modalTabs: document.getElementById("modalTabs"),
    modalImg: document.getElementById("mapPreviewImg"),
    btnCloseModal: document.getElementById("btnCloseModal"),
    toast: document.getElementById("toast")
  };

  let toastTimer = null;
  function showToast(msg) {
    els.toast.textContent = msg;
    els.toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.toast.classList.remove("show"), 3200);
  }

  const demoMap = new DemoMap("map", {
    onDrawClick: (lngLat) => {
      state.drawCoords.push(lngLat);
      updateDrawUI(false);
    },
    onDrawClose: () => {
      if (state.drawCoords.length >= 3) {
        state.drawClosed = true;
        updateDrawUI(false);
      }
    }
  });

  function setView(viewName) {
    state.view = viewName;
    document.querySelectorAll(".state-view").forEach((sec) => {
      sec.classList.toggle("active", sec.id === `view-${viewName}`);
    });
    els.btnBackHome.style.display = viewName === "home" ? "none" : "inline-flex";
    els.panelBody.scrollTop = 0;

    els.drawToolbar.classList.toggle("visible", viewName === "draw");
    els.scanBadge.classList.toggle("visible", viewName === "queue");
    els.mapLegend.classList.toggle("visible", viewName === "result");

    if (viewName !== "draw") {
      demoMap.setDrawMode(false);
    }
  }

  function renderExamplesSkeleton() {
    els.exampleList.innerHTML = [1, 2, 3]
      .map(
        () =>
          '<div class="example-card is-loading" aria-hidden="true"><div class="example-title">Carregando exemplo...</div></div>'
      )
      .join("");
  }

  function renderExamplesList() {
    if (!state.examples.length) {
      els.exampleList.innerHTML = `
        <div class="info-box">
          Nenhum exemplo disponível no momento. Você ainda pode desenhar seu talhão abaixo ou tentar atualizar a página.
        </div>`;
      return;
    }

    els.exampleList.innerHTML = state.examples
      .map((ex, idx) => {
        const info = describeExample(ex);
        const featuredCls = idx === 0 ? " featured" : "";
        const cta =
          idx === 0
            ? `<div class="example-cta"><span>Abrir resultado real e guia em PDF</span>${icon("arrow-right", { size: 14 })}</div>`
            : "";
        return `
          <button type="button" class="example-card${featuredCls}" data-example-id="${escapeHtml(ex.id)}">
            <div class="example-top">
              <span class="example-title">${escapeHtml(ex.nome)}</span>
              <span class="badge badge-real">Dado real</span>
            </div>
            <div class="example-metrics">
              <span class="mono">${escapeHtml(formatHa(ex.area_ha, 2))}</span>
              <span>${escapeHtml(info.variability)}</span>
              <span class="mono">${ex.zonas} ${ex.zonas === 1 ? "zona" : "zonas"} · ${ex.pontos} pontos</span>
            </div>
            <div class="example-desc">${escapeHtml(info.desc)}</div>
            ${cta}
          </button>`;
      })
      .join("");

    els.exampleList.querySelectorAll("[data-example-id]").forEach((btn) => {
      btn.addEventListener("click", () => openExample(btn.dataset.exampleId));
    });
  }

  function showHome(instant = false) {
    abortPolling();
    setView("home");
    const first = state.examples[0];
    if (first) {
      els.hud.innerHTML = `
        <div class="map-chip map-chip-accent">
          <span class="dot"></span>
          <span>${escapeHtml(first.nome)} · Dado real (<span class="mono" style="white-space:nowrap;">${escapeHtml(formatHa(first.area_ha, 2))}</span>)</span>
        </div>`;
      demoMap.showExampleOutline(first, instant);
    } else {
      els.hud.innerHTML = "";
      demoMap.clearLayers();
    }
  }

  async function openExample(exampleId, instant = false) {
    const ex = state.examples.find((item) => item.id === exampleId);
    try {
      const result = await fetchExampleResult(exampleId);
      state.activeExample = ex || null;
      showResult(result, { source: "example", example: ex, instant });
    } catch (err) {
      showError(err, { instant });
    }
  }

  function enterDrawMode({ keepCoords = false, refit = false, instant = false } = {}) {
    abortPolling();
    if (!keepCoords) {
      state.drawCoords = [];
      state.drawClosed = false;
    }
    setView("draw");
    demoMap.setDrawMode(true, state.drawClosed);
    updateDrawUI(refit, instant);
  }

  function updateDrawUI(refit = false, instant = false) {
    const coords = state.drawCoords;
    const closed = state.drawClosed;
    const ha = geodesicAreaHa(coords);
    const isOver = ha > MAX_AREA_HA;
    const canClose = !closed && coords.length >= 3;
    const isValidPoly = coords.length >= 3 && !isOver;

    demoMap.setDrawData(coords, closed, isOver, refit, instant);

    els.btnClosePoly.disabled = !canClose;
    els.btnUndoVertex.disabled = coords.length === 0;
    els.btnResetDraw.disabled = coords.length === 0;

    els.drawMeterCard.classList.toggle("is-over", isOver);
    els.drawAreaVal.textContent = formatHa(ha, 1);
    els.drawVerticesCount.textContent =
      coords.length === 1 ? "1 vértice" : `${coords.length} vértices`;
    els.drawMeterFill.style.width = `${Math.min(100, (ha / MAX_AREA_HA) * 100)}%`;

    if (isOver) {
      els.drawStatusMsg.className = "alert-inline alert-err";
      els.drawStatusMsg.innerHTML = `
        ${icon("alert-circle", { size: 16 })}
        <div><strong>Acima do limite de 200 ha.</strong> Reduza o polígono ou divida o talhão em partes menores para habilitar o cálculo.</div>`;
    } else if (coords.length < 3) {
      els.drawStatusMsg.className = "alert-inline alert-warn";
      els.drawStatusMsg.innerHTML = `
        ${icon("info", { size: 16 })}
        <div>Adicione pelo menos 3 pontos no mapa para formar o contorno do talhão.</div>`;
    } else if (!closed) {
      els.drawStatusMsg.className = "alert-inline alert-ok";
      els.drawStatusMsg.innerHTML = `
        ${icon("check", { size: 16, strokeWidth: 2.2 })}
        <div><strong>Área dentro do limite.</strong> Você já pode gerar zonas ou clicar em "Fechar contorno" para travar os vértices.</div>`;
    } else {
      els.drawStatusMsg.className = "alert-inline alert-ok";
      els.drawStatusMsg.innerHTML = `
        ${icon("check", { size: 16, strokeWidth: 2.2 })}
        <div><strong>Contorno fechado dentro do limite.</strong> Pronto para gerar zonas de manejo a partir das últimas 3 safras.</div>`;
    }

    els.btnGenerateZones.disabled = !isValidPoly;

    if (state.view === "draw") {
      const haLabel = coords.length >= 3 ? formatHa(ha, 1) : "0,0 ha";
      els.hud.innerHTML = `
        <div class="map-chip ${isOver ? "map-chip-err" : "map-chip-accent"}">
          <span class="dot"></span>
          <span>Desenhando talhão</span>
          <strong class="mono">${escapeHtml(haLabel)} / 200 ha</strong>
        </div>`;
    }
  }

  function abortPolling() {
    if (state.pollController) {
      state.pollController.abort();
      state.pollController = null;
    }
  }

  async function handleSubmitPolygon() {
    const coords = state.drawCoords;
    if (coords.length < 3) return;
    const areaHa = geodesicAreaHa(coords);
    if (areaHa > MAX_AREA_HA) {
      showError(
        new ApiError(400, {
          erro: "area_acima_limite",
          area_ha: Number(areaHa.toFixed(1)),
          limite_ha: MAX_AREA_HA
        })
      );
      return;
    }

    state.lastSubmittedCoords = coords.map(([lon, lat]) => [lon, lat]);
    state.drawClosed = true;
    els.btnGenerateZones.disabled = true;

    const feature = toPolygonFeature(coords);
    try {
      const submission = await submitJob(feature);
      await startJobTracking(submission, areaHa);
    } catch (err) {
      showError(err);
    }
  }

  async function startJobTracking(submission, areaHa) {
    abortPolling();
    const controller = new AbortController();
    state.pollController = controller;

    if (!submission.cached) {
      enterQueueView({
        status: "queued",
        posicao: submission.posicao || 1,
        etapa: null,
        eta_s: null,
        areaHa
      });
    }

    try {
      const result = await pollJob(submission.jobId, {
        signal: controller.signal,
        onUpdate: (job) => {
          if (job.status === "queued" || job.status === "running") {
            if (state.view !== "queue") {
              enterQueueView({ ...job, areaHa });
            } else {
              updateQueueUI({ ...job, areaHa });
            }
          }
        }
      });

      state.pollController = null;
      if (result) {
        await finishQueueSteps(areaHa);
        showResult(result, { source: "job" });
      } else {
        throw new ApiError(503, { erro: "satelite_indisponivel" });
      }
    } catch (err) {
      state.pollController = null;
      if (err.name === "AbortError") return;
      showError(err);
    }
  }

  function enterQueueView(jobState) {
    setView("queue");
    demoMap.showQueueOutline(state.lastSubmittedCoords, false);
    updateQueueUI(jobState);
  }

  // The last steps take under a second on the server: show them completing instead of skipping them.
  async function finishQueueSteps(areaHa) {
    if (state.view !== "queue") return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    for (let i = 1; i <= QUEUE_STEPS.length; i += 1) {
      updateQueueUI({ status: "running", etapa: QUEUE_STEPS[Math.min(i, QUEUE_STEPS.length - 1)].key, doneCount: i, areaHa });
      if (!reduced) await new Promise((resolve) => setTimeout(resolve, 220));
    }
  }

  function updateQueueUI(jobState) {
    const isRunning = jobState.status === "running";
    const pos = Number(jobState.posicao || 1);
    const activeIdx = QUEUE_STEPS.findIndex((s) => s.key === jobState.etapa);
    const progress = jobState.progresso && jobState.etapa === "calcular_safras" ? jobState.progresso : null;
    const doneCount = jobState.doneCount ?? (isRunning && activeIdx >= 0 ? activeIdx : 0);

    if (isRunning) {
      els.queuePosLabel.textContent = "Status da execução";
      els.queuePosText.textContent = "Processando seu talhão";
    } else {
      els.queuePosLabel.textContent = "Posição atual";
      els.queuePosText.textContent = `Você é o ${pos}º da fila`;
    }

    els.queueEtaText.textContent =
      jobState.eta_s != null ? formatDurationPt(jobState.eta_s) : "Calculando...";

    // Weighted by real duration: reading each season's scenes is most of the job.
    let pct = 14;
    if (jobState.doneCount != null) {
      pct = Math.round(85 + (15 * jobState.doneCount) / QUEUE_STEPS.length);
    } else if (progress) {
      pct = Math.round(20 + (60 * (progress.atual - 1)) / progress.total);
    } else if (isRunning && activeIdx >= 0) {
      pct = [15, 80, 88, 93][activeIdx];
    } else if (isRunning) {
      pct = 22;
    } else if (pos === 1) {
      pct = 18;
    }
    els.queueProgressFill.style.width = `${pct}%`;
    els.queueProgressTrack.setAttribute("aria-valuenow", String(pct));

    const areaVal = jobState.areaHa ?? geodesicAreaHa(state.lastSubmittedCoords);
    els.queueMetaText.innerHTML = `Área em análise: <strong class="mono">${escapeHtml(formatHa(areaVal, 1))}</strong> · Últimas 3 safras (Sentinel-2)`;

    const stepBadgeCount = Math.min(QUEUE_STEPS.length, isRunning && activeIdx >= 0 ? Math.max(activeIdx + 1, doneCount) : 0);
    els.queueStepsCount.textContent = `${stepBadgeCount} de ${QUEUE_STEPS.length}`;

    els.pipelineList.innerHTML = QUEUE_STEPS.map((step, i) => {
      let cls = "";
      let statusTxt = "Aguardando";
      let iconHtml = `<span class="mono" style="font-size:10px;">${step.num}</span>`;

      if (isRunning && activeIdx >= 0) {
        if (i < doneCount || (i < activeIdx && jobState.doneCount == null)) {
          cls = " is-done";
          statusTxt = "Concluído";
          iconHtml = icon("check", { size: 12, strokeWidth: 2.5 });
        } else if (i === activeIdx) {
          cls = " is-running";
          statusTxt = progress && step.key === "calcular_safras"
            ? `Safra ${progress.atual} de ${progress.total}`
            : "Em andamento";
          iconHtml = icon("loader-2", { size: 12, strokeWidth: 2.4, className: "spin-icon" });
        }
      }

      return `
        <div class="pipe-item${cls}">
          <div class="pipe-icon" aria-hidden="true">${iconHtml}</div>
          <div style="flex:1;">
            <div class="pipe-title">
              <span>${escapeHtml(step.title)}</span>
              <span class="pipe-status">${statusTxt}</span>
            </div>
            <div class="pipe-sub">${escapeHtml(step.sub)}</div>
          </div>
        </div>`;
    }).join("");

    els.hud.innerHTML = `
      <div class="map-chip map-chip-accent">
        <span class="dot"></span>
        <span>${isRunning ? "Processando análise" : `Você é o ${pos}º da fila`} · <strong class="mono">${escapeHtml(formatHa(areaVal, 1))}</strong></span>
      </div>`;

    const currentStepObj = activeIdx >= 0 ? QUEUE_STEPS[activeIdx] : null;
    els.scanText.textContent = currentStepObj
      ? (progress ? `${currentStepObj.title}: safra ${progress.atual} de ${progress.total}` : `${currentStepObj.title} (Sentinel-2)`)
      : "Na fila de processamento Sentinel-2 (3 safras)";
  }

  function showResult(result, { source = "job", example = null, instant = false } = {}) {
    state.lastResult = result;
    state.lastResultSource = source;
    setView("result");

    const resumo = result?.resumo || {};
    const zones = [...(resumo.zonas || [])].sort((a, b) => a.zona - b.zona);
    const zoneCount = zones.length || 1;
    const isUniform = zoneCount === 1;

    const totalPoints =
      resumo.pontos_coleta ??
      zones.reduce((sum, z) => sum + Number(z.subamostras || 0), 0) ??
      (result.pontos?.features?.length || 0);
    const subPerZone = resumo.amostragem?.subamostras_por_zona || 10;
    const edgeDist = resumo.amostragem?.distancia_borda_m ?? 20;
    const areaMapped = resumo.area_mapeada_ha ?? zones.reduce((s, z) => s + Number(z.area_ha || 0), 0);
    const areaTotal = resumo.area_talhao_ha ?? resumo.area_poligono_ha ?? areaMapped;

    const seasonsList = (resumo.safras || []).map((s) => s.ano);
    const seasonRange =
      seasonsList.length >= 2
        ? `${Math.min(...seasonsList)} a ${Math.max(...seasonsList)}`
        : seasonsList[0]
          ? String(seasonsList[0])
          : "últimas 3 safras";
    const totalScenes = (resumo.safras || []).reduce((acc, s) => acc + (s.cenas?.length || 0), 0);
    const minDelta = formatNumber(resumo.diferenca_minima_zonas ?? 0.05, 2);

    const talhaoNome =
      example?.nome ||
      resumo.talhao?.nome ||
      resumo.talhao?.municipio ||
      "Talhão analisado";
    const locLabel =
      source === "example"
        ? `${talhaoNome} · Pivô de demonstração`
        : `${talhaoNome} · Análise sob demanda`;
    const originBadge =
      source === "example"
        ? '<span class="badge badge-real">Dado real</span>'
        : '<span class="badge badge-ok">Concluído</span>';

    const sealText = isUniform ? "Talhão uniforme" : `${zoneCount} zonas de manejo`;
    const sealRight = isUniform
      ? "1 zona (Z1)"
      : zones.map((z) => `Z${z.zona}`).join(" · ");
    const headline = isUniform
      ? `Coletar 1 amostra composta de ${totalPoints} subamostras`
      : `Coletar ${zoneCount} amostras compostas (${totalPoints} subamostras)`;

    let whyText = resumo.aviso;
    if (!whyText) {
      whyText = isUniform
        ? `Nas ${seasonsList.length || 3} safras de soja (${seasonRange}), nenhuma área manteve diferença de NDVI acima de ${minDelta} em 2 ou mais safras. Dividir o pivô não traria ganho prático na coleta.`
        : `Faixas distintas do talhão mantiveram diferença de NDVI relativo acima de ${minDelta} nas safras avaliadas (${seasonRange}). Separar a coleta evita misturar solo de vigor baixo e alto na mesma amostra.`;
    }

    const chartSvg = renderNdviChartSvg(resumo);
    const chartBlock = isUniform
      ? `
        <div class="card-block">
          <div class="card-title-row">
            <span class="card-title">NDVI relativo por safra</span>
            <span class="card-subtitle mono">Média Z1: ${formatNumber(zones[0]?.ndvi_relativo_medio ?? 1, 4)}</span>
          </div>
          <div class="chart-wrap">${chartSvg}</div>
          <div class="chart-caption">
            O valor <strong class="mono">1,00</strong> é a mediana do talhão. Os ciclos ficaram dentro da faixa uniforme, sem manchas persistentes para separar.
          </div>
        </div>`
      : `
        <div class="card-block">
          <div class="card-title-row">
            <span class="card-title">Resumo por zona e safra</span>
            <span class="card-subtitle">${seasonsList.length || 3} safras (${escapeHtml(seasonRange)})</span>
          </div>
          <table class="zones-table">
            <thead>
              <tr>
                <th>Zona</th>
                <th class="num">Área</th>
                <th class="num">%</th>
                <th class="num">NDVI rel.</th>
                <th class="num">Pontos</th>
              </tr>
            </thead>
            <tbody>
              ${zones
                .map((z) => {
                  const col = getZoneColor(z.zona, zoneCount);
                  const tier = zoneTierLabel(z.zona, zoneCount);
                  const zLabel = tier ? `Z${z.zona} ${tier}` : `Zona ${z.zona}`;
                  return `
                    <tr>
                      <td><span class="zone-name-cell"><span class="legend-swatch" style="background:${col};"></span>${escapeHtml(zLabel)}</span></td>
                      <td class="num">${escapeHtml(formatHa(z.area_ha, 1))}</td>
                      <td class="num">${Math.round(Number(z.percentual_area_mapeada || 0))}%</td>
                      <td class="num">${escapeHtml(formatNumber(z.ndvi_relativo_medio, 3))}</td>
                      <td class="num">${Number(z.subamostras || subPerZone)}</td>
                    </tr>`;
                })
                .join("")}
            </tbody>
          </table>
          <div class="chart-wrap">${chartSvg}</div>
          <div class="chart-caption">
            Diferença persistente acima de <strong class="mono">${minDelta}</strong> entre zonas em pelo menos ${resumo.persistencia?.safras_exigidas || 2} das ${resumo.persistencia?.safras || 3} safras.
          </div>
        </div>`;

    const arquivos = result.arquivos || {};
    const thumbSrc = arquivos.zonas_png || "";
    const hasMaps = Boolean(arquivos.zonas_png || arquivos.ndvi_png);

    const techItems = [];
    if (resumo.data_cor_real) techItems.push(`<span>Base: <strong>${escapeHtml(formatDateBr(resumo.data_cor_real))}</strong></span>`);
    if (resumo.tile_mgrs) techItems.push(`<span>Tile: <strong>${escapeHtml(resumo.tile_mgrs)}</strong></span>`);
    if (resumo.area_poligono_ha) techItems.push(`<span>Polígono: <strong>${escapeHtml(formatHa(resumo.area_poligono_ha, 2))}</strong></span>`);
    if (resumo.centro_pivo?.lat != null && resumo.centro_pivo?.lon != null) {
      techItems.push(
        `<span>Centro: <strong>${Number(resumo.centro_pivo.lat).toFixed(4)}, ${Number(resumo.centro_pivo.lon).toFixed(4)}</strong></span>`
      );
    }

    const scenesText = totalScenes ? ` (${totalScenes} cenas analisadas)` : "";

    els.viewResult.innerHTML = `
      <div class="result-head">
        <div class="result-meta-row">
          <span class="result-loc">
            ${icon("map-pin", { size: 13 })}
            ${escapeHtml(locLabel)}
          </span>
          ${originBadge}
        </div>
      </div>

      <div class="decision-card">
        <div class="decision-seal-row">
          <span class="decision-seal">
            ${icon(isUniform ? "check" : "layers", { size: 13, strokeWidth: 2.3 })}
            ${escapeHtml(sealText)}
          </span>
          <span class="mono" style="font-size:11.5px; color:var(--dbc-ink-2);">${escapeHtml(sealRight)}</span>
        </div>

        <h1 class="decision-headline">${escapeHtml(headline)}</h1>
        <p class="decision-why">${escapeHtml(whyText)}</p>

        <div class="kpi-grid">
          <div class="kpi-box">
            <div class="kpi-val">${zoneCount}</div>
            <div class="kpi-lbl">${zoneCount === 1 ? "amostra composta" : "amostras compostas"}</div>
          </div>
          <div class="kpi-box">
            <div class="kpi-val">${totalPoints}</div>
            <div class="kpi-lbl">subamostras (${edgeDist} m borda)</div>
          </div>
          <div class="kpi-box">
            <div class="kpi-val">${escapeHtml(formatHa(areaMapped, isUniform ? 2 : 1))}</div>
            <div class="kpi-lbl">mapeados (${escapeHtml(formatNumber(areaTotal, 1))} total)</div>
          </div>
        </div>
      </div>

      ${chartBlock}

      <div class="card-block">
        <div class="card-title-row">
          <span class="card-title">Baixar guia e arquivos de campo</span>
          <span class="card-subtitle">Pronto para GPS e técnico</span>
        </div>

        <div class="pdf-card">
          ${
            thumbSrc
              ? `<button type="button" class="pdf-thumb-btn" id="btnPreviewMapsThumb" aria-label="Ampliar visualização do mapa de zonas">
                  <img src="${escapeHtml(thumbSrc)}" alt="Miniatura do mapa de zonas e pontos">
                </button>`
              : ""
          }
          <div class="pdf-info">
            <div>
              <div class="pdf-title">Guia de Amostragem (PDF)</div>
              <div class="pdf-desc">2 páginas com mapa ${isUniform ? "da zona" : `das ${zoneCount} zonas`}, tabela de coordenadas dos ${totalPoints} pontos e campo de profundidade.</div>
            </div>
            <div class="pdf-actions">
              ${
                arquivos.pdf
                  ? `<a class="btn btn-primary btn-sm" href="${escapeHtml(arquivos.pdf)}" download>
                      ${icon("download", { size: 13, strokeWidth: 2.2 })}
                      Baixar PDF
                    </a>`
                  : ""
              }
              ${
                hasMaps
                  ? `<button type="button" class="btn btn-ghost btn-sm" id="btnPreviewMapsText">
                      ${icon("eye", { size: 13 })}
                      Ver mapas
                    </button>`
                  : ""
              }
            </div>
          </div>
        </div>

        <div class="gis-grid">
          ${
            arquivos.geojson
              ? `<a class="gis-btn" href="${escapeHtml(arquivos.geojson)}" download>
                  <div class="gis-btn-top"><span>GeoJSON</span>${icon("download", { size: 13 })}</div>
                  <span class="gis-btn-sub">${totalPoints} pontos</span>
                </a>`
              : ""
          }
          ${
            arquivos.kml
              ? `<a class="gis-btn" href="${escapeHtml(arquivos.kml)}" download>
                  <div class="gis-btn-top"><span>KML</span>${icon("download", { size: 13 })}</div>
                  <span class="gis-btn-sub">Google Earth</span>
                </a>`
              : ""
          }
          ${
            arquivos.shp
              ? `<a class="gis-btn" href="${escapeHtml(arquivos.shp)}" download>
                  <div class="gis-btn-top"><span>Shapefile</span>${icon("download", { size: 13 })}</div>
                  <span class="gis-btn-sub">QGIS (.zip)</span>
                </a>`
              : ""
          }
        </div>
      </div>

      <div class="limits-box" role="note" aria-label="Limitações desta análise">
        <div class="limits-head">
          ${icon("alert-triangle", { size: 15 })}
          <span>Limitações desta demonstração</span>
        </div>
        <ul class="limits-list">
          <li><strong>Sem validação agronômica em campo:</strong> resultado gerado apenas por histórico de satélite (Sentinel-2 L2A, resolução de 10 m).</li>
          <li><strong>Janelas de safra aproximadas:</strong> considera soja entre 01/12 e 28/02 nas safras ${escapeHtml(seasonRange)}${escapeHtml(scenesText)}.</li>
          <li><strong>Não substitui laboratório:</strong> os pontos orientam a coleta, mas a recomendação depende da análise química de solo e do agrônomo.</li>
        </ul>
      </div>

      ${techItems.length ? `<div class="tech-strip mono">${techItems.join("")}</div>` : ""}

      <div class="dbc-cta">
        <div class="dbc-cta-title">Quer levar esse fluxo para sua consultoria ou cooperativa?</div>
        <div class="dbc-cta-body">
          A DBC Tech adapta o processamento para seus limites de talhões, calendário de safras da região e padrão de laudo da equipe.
        </div>
        <a class="btn btn-secondary btn-block" href="${DBC_CONTACT_URL}" target="_blank" rel="noopener noreferrer">
          ${icon("message-circle", { size: 15 })}
          Conversar com a DBC Tech
        </a>
      </div>
    `;

    // Bind preview modal
    state.modalImages = [];
    if (arquivos.zonas_png) {
      state.modalImages.push({ label: "Mapa de zonas", src: arquivos.zonas_png });
    }
    if (arquivos.ndvi_png) {
      state.modalImages.push({ label: "NDVI relativo", src: arquivos.ndvi_png });
    }
    document.getElementById("btnPreviewMapsThumb")?.addEventListener("click", () => openModal(0, talhaoNome));
    document.getElementById("btnPreviewMapsText")?.addEventListener("click", () => openModal(0, talhaoNome));

    // Atualiza mapa e legenda
    demoMap.showResult(result.zonas, result.pontos, zoneCount, instant);

    if (isUniform) {
      els.mapLegend.innerHTML = `
        <div class="map-legend-title">Camadas no mapa</div>
        <div class="legend-row">
          <span class="legend-key"><span class="legend-swatch" style="background:rgba(126,230,92,0.34); border-color:#dffb78;"></span>Z1 (Única · 100%)</span>
          <span class="mono" style="color:var(--dbc-ink-2);">${escapeHtml(formatHa(areaMapped, 2))}</span>
        </div>
        <div class="legend-row">
          <span class="legend-key"><span class="legend-pt">1</span>Subamostras</span>
          <span class="mono" style="color:var(--dbc-ink-2);">${totalPoints} pts</span>
        </div>`;
    } else {
      els.mapLegend.innerHTML = `
        <div class="map-legend-title">Zonas identificadas</div>
        ${zones
          .map((z) => {
            const col = getZoneColor(z.zona, zoneCount);
            const tier = zoneTierLabel(z.zona, zoneCount);
            return `
              <div class="legend-row">
                <span class="legend-key"><span class="legend-swatch" style="background:${col};"></span>Z${z.zona}${tier ? ` Vigor ${tier.toLowerCase()}` : ""}</span>
                <span class="mono" style="color:var(--dbc-ink-2);">${escapeHtml(formatHa(z.area_ha, 1))}</span>
              </div>`;
          })
          .join("")}`;
    }

    const hudPrefix = source === "example" ? `${escapeHtml(talhaoNome)} · <strong>Dado real</strong>` : escapeHtml(talhaoNome);
    const hudSummary = isUniform ? "Talhão uniforme" : `${zoneCount} zonas · ${totalPoints} pontos`;
    els.hud.innerHTML = `
      <div class="map-chip map-chip-accent">
        <span class="dot"></span>
        <span>${hudPrefix} · ${hudSummary}</span>
      </div>`;
  }

  function buildErrorSpec(err) {
    const code = err?.code || err?.payload?.erro || "satelite_indisponivel";
    const p = err?.payload || {};

    if (code === "area_acima_limite") {
      const ha = Number(p.area_ha ?? geodesicAreaHa(state.drawCoords));
      const lim = Number(p.limite_ha ?? MAX_AREA_HA);
      return {
        code,
        isWarn: false,
        iconName: "alert-triangle",
        iconColor: "#ff8e84",
        title: `Área acima de ${lim} ha`,
        badgeClass: "badge-err",
        badgeText: formatHa(ha, 1),
        hudClass: "map-chip-err",
        hudHtml: `Polígono acima do limite: <strong class="mono">${escapeHtml(formatHa(ha, 1))}</strong> (máx. ${lim} ha)`,
        msgHtml: `O contorno desenhado tem <strong class="mono">${escapeHtml(formatHa(ha, 1))}</strong> e passa do limite de <strong class="mono">${lim} ha</strong> desta demonstração pública. Reduza o polígono ou divida o talhão em duas partes.`,
        secondaryBtn: { id: "btnErrAdjustDraw", label: "Ajustar desenho", action: "draw" }
      };
    }

    if (code === "poligono_invalido") {
      return {
        code,
        isWarn: false,
        iconName: "alert-triangle",
        iconColor: "#ff8e84",
        title: "Contorno precisa de ajuste",
        badgeClass: "badge-err",
        badgeText: "Geometria",
        hudClass: "map-chip-err",
        hudHtml: "Contorno inválido · ajuste os vértices no mapa",
        msgHtml: escapeHtml(
          p.detalhe ||
            "O polígono desenhado tem cruzamentos ou cobertura insuficiente. Ajuste os vértices para formar uma área fechada simples."
        ),
        secondaryBtn: { id: "btnErrAdjustDraw", label: "Ajustar desenho", action: "draw" }
      };
    }

    if (code === "limite_por_hora") {
      const waitLabel = formatRetryTime(p.retry_after_s ?? 2520);
      return {
        code,
        isWarn: true,
        iconName: "clock",
        iconColor: "#f4cd6d",
        title: "Limite de 3 análises por hora atingido",
        badgeClass: "badge-warn",
        badgeText: waitLabel,
        hudClass: "map-chip-warn",
        hudHtml: `Limite de 3 análises por hora · próxima liberação em <strong class="mono">${escapeHtml(waitLabel)}</strong>`,
        msgHtml: `Você já rodou 3 análises nesta hora. Para manter a demonstração aberta sem custo, a próxima análise sob demanda libera em <strong class="mono">${escapeHtml(waitLabel)}</strong>.`,
        linkBtn: { label: "Preciso analisar mais áreas", href: DBC_CONTACT_URL }
      };
    }

    if (code === "fila_cheia") {
      return {
        code,
        isWarn: true,
        iconName: "clock",
        iconColor: "#f4cd6d",
        title: "Fila temporariamente cheia",
        badgeClass: "badge-warn",
        badgeText: "Aguarde",
        hudClass: "map-chip-warn",
        hudHtml: "Fila de processamento cheia · pivôs de exemplo disponíveis",
        msgHtml:
          "Muitas pessoas enviaram análises ao mesmo tempo agora. Enquanto a fila esvazia, você pode explorar os pivôs de exemplo ou tentar novamente em instantes.",
        secondaryBtn: { id: "btnErrRetry", label: "Tentar novamente", action: "retry" }
      };
    }

    return {
      code: "satelite_indisponivel",
      isWarn: false,
      iconName: "wifi-off",
      iconColor: "#ff8e84",
      title: "Satélite indisponível no momento",
      badgeClass: "badge-err",
      badgeText: "Sentinel-2",
      hudClass: "map-chip-err",
      hudHtml: "Catálogo Sentinel-2 indisponível · pivôs de exemplo disponíveis",
      msgHtml: escapeHtml(
        err?.payload?.mensagem ||
          "O catálogo público de imagens Sentinel-2 não respondeu agora. Enquanto o serviço volta, veja os pivôs de exemplo, que ficam prontos para consulta imediata."
      ),
      secondaryBtn: { id: "btnErrRetry", label: "Tentar novamente", action: "retry" }
    };
  }

  function showError(err, { instant = false } = {}) {
    abortPolling();
    setView("error");
    const spec = buildErrorSpec(err);

    const secondaryHtml = spec.secondaryBtn
      ? `<button type="button" class="btn btn-ghost btn-sm" id="${spec.secondaryBtn.id}">${escapeHtml(spec.secondaryBtn.label)}</button>`
      : spec.linkBtn
        ? `<a class="btn btn-ghost btn-sm" href="${escapeHtml(spec.linkBtn.href)}" target="_blank" rel="noopener noreferrer">${escapeHtml(spec.linkBtn.label)}</a>`
        : "";

    els.viewError.innerHTML = `
      <div>
        <div class="section-kicker">
          <span>Não foi possível concluir agora</span>
          <span class="mono">Recuperação</span>
        </div>
        <h1 class="panel-title">${escapeHtml(spec.title)}</h1>
      </div>

      <div class="error-card${spec.isWarn ? " is-warn" : ""}" role="alert">
        <div class="error-head">
          <span class="error-title">
            ${icon(spec.iconName, { size: 16, color: spec.iconColor })}
            ${escapeHtml(spec.title)}
          </span>
          <span class="badge ${spec.badgeClass}">${escapeHtml(spec.badgeText)}</span>
        </div>
        <p class="error-msg">${spec.msgHtml}</p>
        <div class="error-actions">
          <button type="button" class="btn btn-primary btn-sm" id="btnErrExamples">Ver pivôs de exemplo</button>
          ${secondaryHtml}
        </div>
      </div>

      <div class="info-box">
        Os 3 pivôs de exemplo são pré-processados com dados reais de satélite e abrem instantaneamente, sem consumir o limite por hora.
      </div>
    `;

    document.getElementById("btnErrExamples")?.addEventListener("click", () => showHome(false));
    document.getElementById("btnErrAdjustDraw")?.addEventListener("click", () => {
      enterDrawMode({ keepCoords: true, refit: true });
    });
    document.getElementById("btnErrRetry")?.addEventListener("click", () => {
      if (state.drawCoords.length >= 3) {
        handleSubmitPolygon();
      } else {
        enterDrawMode({ keepCoords: false });
      }
    });

    els.hud.innerHTML = `
      <div class="map-chip ${spec.hudClass}">
        <span class="dot"></span>
        <span>${spec.hudHtml}</span>
      </div>`;

    const fallbackGeo = state.examples[0]?.poligono || null;
    demoMap.showErrorOverlay(spec.code, state.drawCoords, fallbackGeo, instant);
  }

  function openModal(idx, titleLabel) {
    if (!state.modalImages.length) return;
    state.modalActiveIdx = Math.max(0, Math.min(idx, state.modalImages.length - 1));
    const current = state.modalImages[state.modalActiveIdx];
    els.modalTitle.textContent = current.label;
    els.modalSubtitle.textContent = `${titleLabel || "Análise"} · Sentinel-2 L2A`;
    els.modalImg.src = current.src;
    els.modalImg.alt = `${current.label} de ${titleLabel || "talhão"}`;

    if (state.modalImages.length > 1) {
      els.modalTabs.innerHTML = state.modalImages
        .map(
          (item, i) =>
            `<button type="button" class="modal-tab" role="tab" aria-selected="${i === state.modalActiveIdx}" data-modal-idx="${i}">${escapeHtml(item.label)}</button>`
        )
        .join("");
      els.modalTabs.querySelectorAll("[data-modal-idx]").forEach((btn) => {
        btn.addEventListener("click", () => openModal(Number(btn.dataset.modalIdx), titleLabel));
      });
    } else {
      els.modalTabs.innerHTML = "";
    }

    els.modal.classList.add("open");
  }

  function closeModal() {
    els.modal.classList.remove("open");
  }

  // Eventos globais da casca
  els.btnBackHome.addEventListener("click", () => showHome(false));
  els.btnStartDraw.addEventListener("click", () => enterDrawMode({ keepCoords: false }));

  els.btnClosePoly.addEventListener("click", () => {
    if (state.drawCoords.length >= 3) {
      state.drawClosed = true;
      updateDrawUI(false);
    }
  });

  els.btnUndoVertex.addEventListener("click", () => {
    if (state.drawCoords.length > 0) {
      state.drawCoords.pop();
      state.drawClosed = false;
      updateDrawUI(false);
    }
  });

  els.btnResetDraw.addEventListener("click", () => {
    state.drawCoords = [];
    state.drawClosed = false;
    updateDrawUI(false);
  });

  els.btnGenerateZones.addEventListener("click", handleSubmitPolygon);
  els.btnCancelQueue.addEventListener("click", () => showHome(false));

  els.btnCloseModal.addEventListener("click", closeModal);
  els.modal.addEventListener("click", (e) => {
    if (e.target === els.modal) closeModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeModal();
  });

  els.sheetHandle.addEventListener("click", () => {
    const expanded = els.sidePanel.classList.toggle("sheet-expanded");
    els.sheetHandle.setAttribute("aria-expanded", String(expanded));
  });

  // Inicialização
  renderExamplesSkeleton();
  try {
    state.examples = await fetchExamples();
    renderExamplesList();
    showHome(true);
  } catch (err) {
    state.examples = [];
    renderExamplesList();
    showToast("Não foi possível carregar os exemplos no momento.");
    void err;
  }

  // Hook apenas no modo ?mock=1 para testes automatizados e captura determinística
  if (isMock) {
    window.__demoApp = {
      getState: () => ({
        view: state.view,
        examplesCount: state.examples.length,
        drawVertices: state.drawCoords.length
      }),
      openExample: (id, instant = true) => openExample(id, instant),
      enterDraw: (coords, closed = false, instant = true) => {
        if (coords) {
          state.drawCoords = coords.map(([lon, lat]) => [lon, lat]);
          state.drawClosed = closed;
        }
        enterDrawMode({ keepCoords: Boolean(coords), refit: Boolean(coords), instant });
      },
      submitDraw: () => handleSubmitPolygon(),
      showQueueSnapshot: (jobState, coords) => {
        if (coords) state.lastSubmittedCoords = coords;
        enterQueueView(jobState);
        demoMap.showQueueOutline(state.lastSubmittedCoords, true);
      },
      triggerError: (status, payload, coords) => {
        if (coords) state.drawCoords = coords;
        showError(new ApiError(status, payload), { instant: true });
      },
      showHome: () => showHome(true),
      fitBoundsInstant: (geojson) => {
        const coords = collectCoords(geojson);
        demoMap.fitToCoords(coords, true);
      }
    };
  }
}

bootstrap();
