// Controlador principal da demo pública de zonas de manejo (DBC Tech)

import { ApiError, fetchExampleResult, fetchExamples, pollJob, submitJob } from "./api.js";
import { renderNdviChartSvg } from "./chart.js";
import { collectCoords, formatHa, formatNumber, geodesicAreaHa, toPolygonFeature } from "./geo.js";
import { formatDate, getLang, initLangSwitch, t, translateExampleName } from "./i18n.js";
import { icon } from "./icons.js";
import { DemoMap, getZoneColor } from "./map.js";

const MAX_AREA_HA = 200;
const DBC_CONTACT_URL = "https://dbctech.com.br";

function getQueueSteps() {
  return [
    {
      key: "buscar_imagens",
      num: 1,
      title: t("queue.step1Title"),
      sub: t("queue.step1Sub")
    },
    {
      key: "calcular_safras",
      num: 2,
      title: t("queue.step2Title"),
      sub: t("queue.step2Sub")
    },
    {
      key: "persistencia",
      num: 3,
      title: t("queue.step3Title"),
      sub: t("queue.step3Sub")
    },
    {
      key: "pontos",
      num: 4,
      title: t("queue.step4Title"),
      sub: t("queue.step4Sub")
    }
  ];
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function formatDuration(seconds) {
  const s = Math.max(0, Math.round(Number(seconds) || 0));
  if (s >= 60) {
    const mins = Math.floor(s / 60);
    const rem = s % 60;
    return rem ? t("time.approxMinSec", { mins, rem }) : t("time.approxMin", { mins });
  }
  return t("time.approxSec", { s });
}

function formatRetryTime(seconds) {
  const s = Math.max(1, Math.round(Number(seconds) || 60));
  if (s >= 120) {
    return t("time.retryMins", { mins: Math.ceil(s / 60) });
  }
  if (s >= 60) {
    return t("time.retryOneMin");
  }
  return t("time.retrySecs", { s });
}

function describeExample(ex) {
  if (ex.zonas === 1) {
    return {
      variability: t("home.exampleUniformVar"),
      desc: t("home.exampleUniformDesc")
    };
  }
  if (ex.zonas === 2) {
    return {
      variability: t("home.exampleModVar"),
      desc: t("home.exampleModDesc")
    };
  }
  return {
    variability: t("home.exampleHighVar"),
    desc: t("home.exampleHighDesc", { zones: ex.zonas })
  };
}

function zoneTierLabel(zoneIndex, totalZones) {
  if (totalZones === 2) return zoneIndex === 1 ? t("result.tierLow") : t("result.tierHigh");
  if (totalZones === 3) {
    if (zoneIndex === 1) return t("result.tierLow");
    if (zoneIndex === 2) return t("result.tierMed");
    return t("result.tierHigh");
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
    examplesLoaded: false,
    activeExample: null,
    drawCoords: [],
    drawClosed: false,
    lastSubmittedCoords: [],
    lastQueueJobState: null,
    lastResult: null,
    lastResultSource: "example", // "example" | "job"
    lastError: null,
    pollController: null,
    modalImages: [],
    modalActiveIdx: 0,
    modalTitleLabel: ""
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

  initLangSwitch({
    onChange: () => rerenderActiveView(),
    getScrollContainer: () => els.panelBody
  });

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
          `<div class="example-card is-loading" aria-hidden="true"><div class="example-title">${escapeHtml(t("home.loadingExample"))}</div></div>`
      )
      .join("");
  }

  function renderExamplesList() {
    if (!state.examples.length) {
      els.exampleList.innerHTML = `
        <div class="info-box">
          ${escapeHtml(t("home.noExamples"))}
        </div>`;
      return;
    }

    els.exampleList.innerHTML = state.examples
      .map((ex, idx) => {
        const info = describeExample(ex);
        const featuredCls = idx === 0 ? " featured" : "";
        const zoneWord = ex.zonas === 1 ? t("home.zoneSingular") : t("home.zonePlural");
        const metricsLabel = t("home.exampleMetrics", {
          zones: ex.zonas,
          zoneWord,
          points: ex.pontos
        });
        const cta =
          idx === 0
            ? `<div class="example-cta"><span>${escapeHtml(t("home.exampleCta"))}</span>${icon("arrow-right", { size: 14 })}</div>`
            : "";
        return `
          <button type="button" class="example-card${featuredCls}" data-example-id="${escapeHtml(ex.id)}">
            <div class="example-top">
              <span class="example-title">${escapeHtml(translateExampleName(ex))}</span>
              <span class="badge badge-real">${escapeHtml(t("home.badgeReal"))}</span>
            </div>
            <div class="example-metrics">
              <span class="mono">${escapeHtml(formatHa(ex.area_ha, 2))}</span>
              <span>${escapeHtml(info.variability)}</span>
              <span class="mono">${escapeHtml(metricsLabel)}</span>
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

  function renderHomeHud() {
    const first = state.examples[0];
    if (first) {
      const label = t("home.hudReal", { name: translateExampleName(first) });
      els.hud.innerHTML = `
        <div class="map-chip map-chip-accent">
          <span class="dot"></span>
          <span>${escapeHtml(label)} (<span class="mono" style="white-space:nowrap;">${escapeHtml(formatHa(first.area_ha, 2))}</span>)</span>
        </div>`;
    } else {
      els.hud.innerHTML = "";
    }
  }

  function showHome(instant = false) {
    abortPolling();
    setView("home");
    renderHomeHud();
    const first = state.examples[0];
    if (first) {
      demoMap.showExampleOutline(first, instant);
    } else {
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

  function updateDrawUI(refit = false, instant = false, { skipMap = false } = {}) {
    const coords = state.drawCoords;
    const closed = state.drawClosed;
    const ha = geodesicAreaHa(coords);
    const isOver = ha > MAX_AREA_HA;
    const canClose = !closed && coords.length >= 3;
    const isValidPoly = coords.length >= 3 && !isOver;

    if (!skipMap) {
      demoMap.setDrawData(coords, closed, isOver, refit, instant);
    }

    els.btnClosePoly.disabled = !canClose;
    els.btnUndoVertex.disabled = coords.length === 0;
    els.btnResetDraw.disabled = coords.length === 0;

    els.drawMeterCard.classList.toggle("is-over", isOver);
    els.drawAreaVal.textContent = formatHa(ha, 1);
    els.drawVerticesCount.textContent =
      coords.length === 1
        ? t("draw.vertexSingular")
        : t("draw.vertexPlural", { count: coords.length });
    els.drawMeterFill.style.width = `${Math.min(100, (ha / MAX_AREA_HA) * 100)}%`;

    if (isOver) {
      els.drawStatusMsg.className = "alert-inline alert-err";
      els.drawStatusMsg.innerHTML = `
        ${icon("alert-circle", { size: 16 })}
        <div>${t("draw.statusOverHtml")}</div>`;
    } else if (coords.length < 3) {
      els.drawStatusMsg.className = "alert-inline alert-warn";
      els.drawStatusMsg.innerHTML = `
        ${icon("info", { size: 16 })}
        <div>${escapeHtml(t("draw.statusMinPts"))}</div>`;
    } else if (!closed) {
      els.drawStatusMsg.className = "alert-inline alert-ok";
      els.drawStatusMsg.innerHTML = `
        ${icon("check", { size: 16, strokeWidth: 2.2 })}
        <div>${t("draw.statusOpenOkHtml")}</div>`;
    } else {
      els.drawStatusMsg.className = "alert-inline alert-ok";
      els.drawStatusMsg.innerHTML = `
        ${icon("check", { size: 16, strokeWidth: 2.2 })}
        <div>${t("draw.statusClosedOkHtml")}</div>`;
    }

    els.btnGenerateZones.disabled = !isValidPoly;

    if (state.view === "draw") {
      const haLabel = coords.length >= 3 ? formatHa(ha, 1) : formatHa(0, 1);
      els.hud.innerHTML = `
        <div class="map-chip ${isOver ? "map-chip-err" : "map-chip-accent"}">
          <span class="dot"></span>
          <span>${escapeHtml(t("draw.hudLabel"))}</span>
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
    state.lastQueueJobState = jobState;
    setView("queue");
    demoMap.showQueueOutline(state.lastSubmittedCoords, false);
    updateQueueUI(jobState);
  }

  // The last steps take under a second on the server: show them completing instead of skipping them.
  async function finishQueueSteps(areaHa) {
    if (state.view !== "queue") return;
    const steps = getQueueSteps();
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    for (let i = 1; i <= steps.length; i += 1) {
      updateQueueUI({ status: "running", etapa: steps[Math.min(i, steps.length - 1)].key, doneCount: i, areaHa });
      if (!reduced) await new Promise((resolve) => setTimeout(resolve, 220));
    }
  }

  function updateQueueUI(jobState) {
    state.lastQueueJobState = jobState;
    const steps = getQueueSteps();
    const isRunning = jobState.status === "running";
    const pos = Number(jobState.posicao || 1);
    const activeIdx = steps.findIndex((s) => s.key === jobState.etapa);
    const progress = jobState.progresso && jobState.etapa === "calcular_safras" ? jobState.progresso : null;
    const doneCount = jobState.doneCount ?? (isRunning && activeIdx >= 0 ? activeIdx : 0);

    if (isRunning) {
      els.queuePosLabel.textContent = t("queue.posLabelRunning");
      els.queuePosText.textContent = t("queue.posRunning");
    } else {
      els.queuePosLabel.textContent = t("queue.posLabelQueued");
      els.queuePosText.textContent = t("queue.posQueued", { pos });
    }

    els.queueEtaText.textContent =
      jobState.eta_s != null ? formatDuration(jobState.eta_s) : t("queue.etaCalculating");

    // Weighted by real duration: reading each season's scenes is most of the job.
    let pct = 14;
    if (jobState.doneCount != null) {
      pct = Math.round(85 + (15 * jobState.doneCount) / steps.length);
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
    els.queueMetaText.innerHTML = t("queue.metaHtml", { area: escapeHtml(formatHa(areaVal, 1)) });

    const stepBadgeCount = Math.min(steps.length, isRunning && activeIdx >= 0 ? Math.max(activeIdx + 1, doneCount) : 0);
    els.queueStepsCount.textContent = t("queue.stepsCount", { done: stepBadgeCount, total: steps.length });

    els.pipelineList.innerHTML = steps.map((step, i) => {
      let cls = "";
      let statusTxt = t("queue.statusWaiting");
      let iconHtml = `<span class="mono" style="font-size:10px;">${step.num}</span>`;

      if (isRunning && activeIdx >= 0) {
        if (i < doneCount || (i < activeIdx && jobState.doneCount == null)) {
          cls = " is-done";
          statusTxt = t("queue.statusDone");
          iconHtml = icon("check", { size: 12, strokeWidth: 2.5 });
        } else if (i === activeIdx) {
          cls = " is-running";
          statusTxt = progress && step.key === "calcular_safras"
            ? t("queue.statusSeason", { atual: progress.atual, total: progress.total })
            : t("queue.statusRunning");
          iconHtml = icon("loader-2", { size: 12, strokeWidth: 2.4, className: "spin-icon" });
        }
      }

      return `
        <div class="pipe-item${cls}">
          <div class="pipe-icon" aria-hidden="true">${iconHtml}</div>
          <div style="flex:1;">
            <div class="pipe-title">
              <span>${escapeHtml(step.title)}</span>
              <span class="pipe-status">${escapeHtml(statusTxt)}</span>
            </div>
            <div class="pipe-sub">${escapeHtml(step.sub)}</div>
          </div>
        </div>`;
    }).join("");

    const hudStatus = isRunning ? t("queue.hudRunning") : t("queue.posQueued", { pos });
    els.hud.innerHTML = `
      <div class="map-chip map-chip-accent">
        <span class="dot"></span>
        <span>${escapeHtml(hudStatus)} · <strong class="mono">${escapeHtml(formatHa(areaVal, 1))}</strong></span>
      </div>`;

    const currentStepObj = activeIdx >= 0 ? steps[activeIdx] : null;
    els.scanText.textContent = currentStepObj
      ? (progress
          ? t("queue.scanSeason", { title: currentStepObj.title, atual: progress.atual, total: progress.total })
          : t("queue.scanStage", { title: currentStepObj.title }))
      : t("queue.scanQueued");
  }

  function resolveResultFieldName(resumo, example, source) {
    if (example) return translateExampleName(example);
    if (source === "example") return t("result.defaultFieldName");
    const rawName = resumo?.talhao?.nome;
    if (getLang() === "en" && rawName === "Pivô central (exemplo real)") {
      return resumo?.talhao?.municipio || t("result.defaultFieldName");
    }
    return rawName || resumo?.talhao?.municipio || t("result.defaultFieldName");
  }

  function renderResultContent(result, { source = "job", example = null } = {}) {
    const lang = getLang();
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
        ? t("result.seasonRange", { min: Math.min(...seasonsList), max: Math.max(...seasonsList) })
        : seasonsList[0]
          ? String(seasonsList[0])
          : t("result.seasonFallback");
    const totalScenes = (resumo.safras || []).reduce((acc, s) => acc + (s.cenas?.length || 0), 0);
    const minDelta = formatNumber(resumo.diferenca_minima_zonas ?? 0.05, 2);

    const talhaoNome = resolveResultFieldName(resumo, example, source);
    const locLabel =
      source === "example"
        ? t("result.locExample", { name: talhaoNome })
        : t("result.locJob", { name: talhaoNome });
    const originBadge =
      source === "example"
        ? `<span class="badge badge-real">${escapeHtml(t("result.badgeReal"))}</span>`
        : `<span class="badge badge-ok">${escapeHtml(t("result.badgeDone"))}</span>`;

    const sealText = isUniform ? t("result.sealUniform") : t("result.sealZones", { count: zoneCount });
    const sealRight = isUniform
      ? t("result.sealRightUniform")
      : zones.map((z) => `Z${z.zona}`).join(" · ");
    const headline = isUniform
      ? t("result.headlineUniform", { points: totalPoints })
      : t("result.headlineZones", { zones: zoneCount, points: totalPoints });

    let whyText = lang === "pt-BR" ? resumo.aviso : "";
    if (!whyText) {
      whyText = isUniform
        ? t("result.whyUniform", {
            count: seasonsList.length || 3,
            range: seasonRange,
            delta: minDelta
          })
        : t("result.whyZones", {
            delta: minDelta,
            range: seasonRange
          });
    }

    const chartSvg = renderNdviChartSvg(resumo);
    const chartBlock = isUniform
      ? `
        <div class="card-block">
          <div class="card-title-row">
            <span class="card-title">${escapeHtml(t("result.uniformChartTitle"))}</span>
            <span class="card-subtitle mono">${escapeHtml(t("result.uniformChartSub", { mean: formatNumber(zones[0]?.ndvi_relativo_medio ?? 1, 4) }))}</span>
          </div>
          <div class="chart-wrap">${chartSvg}</div>
          <div class="chart-caption">
            ${t("result.uniformChartCaptionHtml", { one: formatNumber(1, 2) })}
          </div>
        </div>`
      : `
        <div class="card-block">
          <div class="card-title-row">
            <span class="card-title">${escapeHtml(t("result.zonesCardTitle"))}</span>
            <span class="card-subtitle">${escapeHtml(t("result.zonesCardSub", { count: seasonsList.length || 3, range: seasonRange }))}</span>
          </div>
          <table class="zones-table">
            <thead>
              <tr>
                <th>${escapeHtml(t("result.thZone"))}</th>
                <th class="num">${escapeHtml(t("result.thArea"))}</th>
                <th class="num">%</th>
                <th class="num">${escapeHtml(t("result.thNdvi"))}</th>
                <th class="num">${escapeHtml(t("result.thPoints"))}</th>
              </tr>
            </thead>
            <tbody>
              ${zones
                .map((z) => {
                  const col = getZoneColor(z.zona, zoneCount);
                  const tier = zoneTierLabel(z.zona, zoneCount);
                  const zLabel = tier
                    ? t("result.zoneLabel", { num: z.zona, tier })
                    : t("result.zonePrefix", { num: z.zona });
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
            ${t("result.zonesChartCaptionHtml", {
              delta: minDelta,
              req: resumo.persistencia?.safras_exigidas || 2,
              total: resumo.persistencia?.safras || 3
            })}
          </div>
        </div>`;

    const arquivos = result.arquivos || {};
    const thumbSrc = arquivos.zonas_png || "";
    const hasMaps = Boolean(arquivos.zonas_png || arquivos.ndvi_png);

    const techItems = [];
    if (resumo.data_cor_real) {
      techItems.push(`<span>${escapeHtml(t("result.techBase"))} <strong>${escapeHtml(formatDate(resumo.data_cor_real))}</strong></span>`);
    }
    if (resumo.tile_mgrs) {
      techItems.push(`<span>${escapeHtml(t("result.techTile"))} <strong>${escapeHtml(resumo.tile_mgrs)}</strong></span>`);
    }
    if (resumo.area_poligono_ha) {
      techItems.push(`<span>${escapeHtml(t("result.techPolygon"))} <strong>${escapeHtml(formatHa(resumo.area_poligono_ha, 2))}</strong></span>`);
    }
    if (resumo.centro_pivo?.lat != null && resumo.centro_pivo?.lon != null) {
      techItems.push(
        `<span>${escapeHtml(t("result.techCenter"))} <strong>${Number(resumo.centro_pivo.lat).toFixed(4)}, ${Number(resumo.centro_pivo.lon).toFixed(4)}</strong></span>`
      );
    }

    const scenesText = totalScenes ? t("result.scenesCount", { count: totalScenes }) : "";
    const pdfDesc = isUniform
      ? t("result.pdfDescUniform", { points: totalPoints })
      : t("result.pdfDescZones", { zones: zoneCount, points: totalPoints });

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
            <div class="kpi-lbl">${escapeHtml(zoneCount === 1 ? t("result.kpiCompositeSingular") : t("result.kpiCompositePlural"))}</div>
          </div>
          <div class="kpi-box">
            <div class="kpi-val">${totalPoints}</div>
            <div class="kpi-lbl">${escapeHtml(t("result.kpiSubsamples", { dist: edgeDist }))}</div>
          </div>
          <div class="kpi-box">
            <div class="kpi-val">${escapeHtml(formatHa(areaMapped, isUniform ? 2 : 1))}</div>
            <div class="kpi-lbl">${escapeHtml(t("result.kpiMapped", { total: formatNumber(areaTotal, 1) }))}</div>
          </div>
        </div>
      </div>

      ${chartBlock}

      <div class="card-block">
        <div class="card-title-row">
          <span class="card-title">${escapeHtml(t("result.downloadsTitle"))}</span>
          <span class="card-subtitle">${escapeHtml(t("result.downloadsSub"))}</span>
        </div>

        <div class="pdf-card">
          ${
            thumbSrc
              ? `<button type="button" class="pdf-thumb-btn" id="btnPreviewMapsThumb" aria-label="${escapeHtml(t("result.pdfThumbAria"))}">
                  <img src="${escapeHtml(thumbSrc)}" alt="${escapeHtml(t("result.pdfThumbAlt"))}">
                </button>`
              : ""
          }
          <div class="pdf-info">
            <div>
              <div class="pdf-title">${escapeHtml(t("result.pdfTitle"))}</div>
              <div class="pdf-desc">${escapeHtml(pdfDesc)}</div>
            </div>
            <div class="pdf-actions">
              ${
                arquivos.pdf
                  ? `<a class="btn btn-primary btn-sm" href="${escapeHtml(arquivos.pdf)}" download>
                      ${icon("download", { size: 13, strokeWidth: 2.2 })}
                      ${escapeHtml(t("result.pdfBtn"))}
                    </a>`
                  : ""
              }
              ${
                hasMaps
                  ? `<button type="button" class="btn btn-ghost btn-sm" id="btnPreviewMapsText">
                      ${icon("eye", { size: 13 })}
                      ${escapeHtml(t("result.viewMapsBtn"))}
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
                  <span class="gis-btn-sub">${escapeHtml(t("result.gisPoints", { points: totalPoints }))}</span>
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

      <div class="limits-box" role="note" aria-label="${escapeHtml(t("result.limitsAria"))}">
        <div class="limits-head">
          ${icon("alert-triangle", { size: 15 })}
          <span>${escapeHtml(t("result.limitsHead"))}</span>
        </div>
        <ul class="limits-list">
          <li>${t("result.limit1Html")}</li>
          <li>${t("result.limit2Html", { range: escapeHtml(seasonRange), scenes: escapeHtml(scenesText) })}</li>
          <li>${t("result.limit3Html")}</li>
        </ul>
      </div>

      ${techItems.length ? `<div class="tech-strip mono">${techItems.join("")}</div>` : ""}

      <div class="dbc-cta">
        <div class="dbc-cta-title">${escapeHtml(t("result.ctaTitle"))}</div>
        <div class="dbc-cta-body">
          ${escapeHtml(t("result.ctaBody"))}
        </div>
        <a class="btn btn-secondary btn-block" href="${DBC_CONTACT_URL}" target="_blank" rel="noopener noreferrer">
          ${icon("message-circle", { size: 15 })}
          ${escapeHtml(t("result.ctaBtn"))}
        </a>
      </div>
    `;

    // Bind preview modal
    state.modalImages = [];
    if (arquivos.zonas_png) {
      state.modalImages.push({ label: t("modal.zoneMap"), src: arquivos.zonas_png });
    }
    if (arquivos.ndvi_png) {
      state.modalImages.push({ label: t("modal.relNdvi"), src: arquivos.ndvi_png });
    }
    document.getElementById("btnPreviewMapsThumb")?.addEventListener("click", () => openModal(0, talhaoNome));
    document.getElementById("btnPreviewMapsText")?.addEventListener("click", () => openModal(0, talhaoNome));

    if (isUniform) {
      els.mapLegend.innerHTML = `
        <div class="map-legend-title">${escapeHtml(t("result.legendTitleUniform"))}</div>
        <div class="legend-row">
          <span class="legend-key"><span class="legend-swatch" style="background:rgba(126,230,92,0.34); border-color:#dffb78;"></span>${escapeHtml(t("result.legendUniformZ1"))}</span>
          <span class="mono" style="color:var(--dbc-ink-2);">${escapeHtml(formatHa(areaMapped, 2))}</span>
        </div>
        <div class="legend-row">
          <span class="legend-key"><span class="legend-pt">1</span>${escapeHtml(t("result.legendSubsamples"))}</span>
          <span class="mono" style="color:var(--dbc-ink-2);">${escapeHtml(t("result.legendPts", { points: totalPoints }))}</span>
        </div>`;
    } else {
      els.mapLegend.innerHTML = `
        <div class="map-legend-title">${escapeHtml(t("result.legendTitleZones"))}</div>
        ${zones
          .map((z) => {
            const col = getZoneColor(z.zona, zoneCount);
            const tier = zoneTierLabel(z.zona, zoneCount);
            const legendLabel = tier
              ? t("result.legendZoneTier", { num: z.zona, tier: tier.toLowerCase() })
              : t("result.zonePrefix", { num: z.zona });
            return `
              <div class="legend-row">
                <span class="legend-key"><span class="legend-swatch" style="background:${col};"></span>${escapeHtml(legendLabel)}</span>
                <span class="mono" style="color:var(--dbc-ink-2);">${escapeHtml(formatHa(z.area_ha, 1))}</span>
              </div>`;
          })
          .join("")}`;
    }

    const hudPrefix =
      source === "example"
        ? `${escapeHtml(talhaoNome)} · <strong>${escapeHtml(t("result.badgeReal"))}</strong>`
        : escapeHtml(talhaoNome);
    const hudSummary = isUniform
      ? t("result.hudSummaryUniform")
      : t("result.hudSummaryZones", { zones: zoneCount, points: totalPoints });
    els.hud.innerHTML = `
      <div class="map-chip map-chip-accent">
        <span class="dot"></span>
        <span>${hudPrefix} · ${escapeHtml(hudSummary)}</span>
      </div>`;

    return { talhaoNome, zoneCount };
  }

  function showResult(result, { source = "job", example = null, instant = false } = {}) {
    state.lastResult = result;
    state.lastResultSource = source;
    state.activeExample = example || null;
    setView("result");

    const { zoneCount } = renderResultContent(result, { source, example });
    demoMap.showResult(result.zonas, result.pontos, zoneCount, instant);
  }

  function buildErrorSpec(err) {
    const lang = getLang();
    const code = err?.code || err?.payload?.erro || "satelite_indisponivel";
    const p = err?.payload || {};

    if (code === "area_acima_limite") {
      const ha = Number(p.area_ha ?? geodesicAreaHa(state.drawCoords));
      const lim = Number(p.limite_ha ?? MAX_AREA_HA);
      const haFormatted = formatHa(ha, 1);
      return {
        code,
        isWarn: false,
        iconName: "alert-triangle",
        iconColor: "#ff8e84",
        title: t("error.area_acima_limite.title", { lim }),
        badgeClass: "badge-err",
        badgeText: haFormatted,
        hudClass: "map-chip-err",
        hudHtml: t("error.area_acima_limite.hudHtml", { ha: escapeHtml(haFormatted), lim }),
        msgHtml: t("error.area_acima_limite.msgHtml", { ha: escapeHtml(haFormatted), lim }),
        secondaryBtn: { id: "btnErrAdjustDraw", label: t("error.btnAdjustDraw"), action: "draw" }
      };
    }

    if (code === "poligono_invalido") {
      const ptMsg = lang === "pt-BR" && p.detalhe ? p.detalhe : t("error.poligono_invalido.msg");
      return {
        code,
        isWarn: false,
        iconName: "alert-triangle",
        iconColor: "#ff8e84",
        title: t("error.poligono_invalido.title"),
        badgeClass: "badge-err",
        badgeText: t("error.poligono_invalido.badge"),
        hudClass: "map-chip-err",
        hudHtml: t("error.poligono_invalido.hudHtml"),
        msgHtml: escapeHtml(ptMsg),
        secondaryBtn: { id: "btnErrAdjustDraw", label: t("error.btnAdjustDraw"), action: "draw" }
      };
    }

    if (code === "limite_por_hora") {
      const waitLabel = formatRetryTime(p.retry_after_s ?? 2520);
      return {
        code,
        isWarn: true,
        iconName: "clock",
        iconColor: "#f4cd6d",
        title: t("error.limite_por_hora.title"),
        badgeClass: "badge-warn",
        badgeText: waitLabel,
        hudClass: "map-chip-warn",
        hudHtml: t("error.limite_por_hora.hudHtml", { wait: escapeHtml(waitLabel) }),
        msgHtml: t("error.limite_por_hora.msgHtml", { wait: escapeHtml(waitLabel) }),
        linkBtn: { label: t("error.btnMoreAreas"), href: DBC_CONTACT_URL }
      };
    }

    if (code === "fila_cheia") {
      return {
        code,
        isWarn: true,
        iconName: "clock",
        iconColor: "#f4cd6d",
        title: t("error.fila_cheia.title"),
        badgeClass: "badge-warn",
        badgeText: t("error.fila_cheia.badge"),
        hudClass: "map-chip-warn",
        hudHtml: t("error.fila_cheia.hudHtml"),
        msgHtml: escapeHtml(t("error.fila_cheia.msg")),
        secondaryBtn: { id: "btnErrRetry", label: t("error.btnRetry"), action: "retry" }
      };
    }

    if (code === "dados_insuficientes") {
      const ptMsg = lang === "pt-BR" && p.mensagem ? p.mensagem : t("error.dados_insuficientes.msg");
      return {
        code,
        isWarn: true,
        iconName: "alert-triangle",
        iconColor: "#f4cd6d",
        title: t("error.dados_insuficientes.title"),
        badgeClass: "badge-warn",
        badgeText: t("error.dados_insuficientes.badge"),
        hudClass: "map-chip-warn",
        hudHtml: t("error.dados_insuficientes.hudHtml"),
        msgHtml: escapeHtml(ptMsg),
        secondaryBtn: { id: "btnErrAdjustDraw", label: t("error.btnAdjustDraw"), action: "draw" }
      };
    }

    if (code === "tempo_esgotado") {
      const ptMsg = lang === "pt-BR" && p.mensagem ? p.mensagem : t("error.tempo_esgotado.msg");
      return {
        code,
        isWarn: true,
        iconName: "clock",
        iconColor: "#f4cd6d",
        title: t("error.tempo_esgotado.title"),
        badgeClass: "badge-warn",
        badgeText: t("error.tempo_esgotado.badge"),
        hudClass: "map-chip-warn",
        hudHtml: t("error.tempo_esgotado.hudHtml"),
        msgHtml: escapeHtml(ptMsg),
        secondaryBtn: { id: "btnErrRetry", label: t("error.btnRetry"), action: "retry" }
      };
    }

    if (code === "falha_processamento") {
      const ptMsg = lang === "pt-BR" && p.mensagem ? p.mensagem : t("error.falha_processamento.msg");
      return {
        code,
        isWarn: false,
        iconName: "alert-triangle",
        iconColor: "#ff8e84",
        title: t("error.falha_processamento.title"),
        badgeClass: "badge-err",
        badgeText: t("error.falha_processamento.badge"),
        hudClass: "map-chip-err",
        hudHtml: t("error.falha_processamento.hudHtml"),
        msgHtml: escapeHtml(ptMsg),
        secondaryBtn: { id: "btnErrRetry", label: t("error.btnRetry"), action: "retry" }
      };
    }

    const ptMsg = lang === "pt-BR" && p.mensagem ? p.mensagem : t("error.satelite_indisponivel.msg");
    return {
      code: "satelite_indisponivel",
      isWarn: false,
      iconName: "wifi-off",
      iconColor: "#ff8e84",
      title: t("error.satelite_indisponivel.title"),
      badgeClass: "badge-err",
      badgeText: t("error.satelite_indisponivel.badge"),
      hudClass: "map-chip-err",
      hudHtml: t("error.satelite_indisponivel.hudHtml"),
      msgHtml: escapeHtml(ptMsg),
      secondaryBtn: { id: "btnErrRetry", label: t("error.btnRetry"), action: "retry" }
    };
  }

  function renderErrorContent(err) {
    const spec = buildErrorSpec(err);

    const secondaryHtml = spec.secondaryBtn
      ? `<button type="button" class="btn btn-ghost btn-sm" id="${spec.secondaryBtn.id}">${escapeHtml(spec.secondaryBtn.label)}</button>`
      : spec.linkBtn
        ? `<a class="btn btn-ghost btn-sm" href="${escapeHtml(spec.linkBtn.href)}" target="_blank" rel="noopener noreferrer">${escapeHtml(spec.linkBtn.label)}</a>`
        : "";

    els.viewError.innerHTML = `
      <div>
        <div class="section-kicker">
          <span>${escapeHtml(t("error.kickerLeft"))}</span>
          <span class="mono">${escapeHtml(t("error.kickerRight"))}</span>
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
          <button type="button" class="btn btn-primary btn-sm" id="btnErrExamples">${escapeHtml(t("error.viewExamplesBtn"))}</button>
          ${secondaryHtml}
        </div>
      </div>

      <div class="info-box">
        ${escapeHtml(t("error.examplesInfo"))}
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

    return spec;
  }

  function showError(err, { instant = false } = {}) {
    state.lastError = err;
    abortPolling();
    setView("error");
    const spec = renderErrorContent(err);

    const fallbackGeo = state.examples[0]?.poligono || null;
    demoMap.showErrorOverlay(spec.code, state.drawCoords, fallbackGeo, instant);
  }

  function openModal(idx, titleLabel) {
    if (!state.modalImages.length) return;
    state.modalActiveIdx = Math.max(0, Math.min(idx, state.modalImages.length - 1));
    state.modalTitleLabel = titleLabel || "";
    const current = state.modalImages[state.modalActiveIdx];
    els.modalTitle.textContent = current.label;
    els.modalSubtitle.textContent = `${titleLabel || t("modal.defaultAnalysis")} · Sentinel-2 L2A`;
    els.modalImg.src = current.src;
    els.modalImg.alt = t("modal.imgAlt", {
      label: current.label,
      title: titleLabel || t("modal.defaultField")
    });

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

  function rerenderActiveView() {
    if (state.view === "home") {
      if (state.examplesLoaded) {
        renderExamplesList();
        renderHomeHud();
      } else {
        renderExamplesSkeleton();
      }
      return;
    }
    if (state.view === "draw") {
      updateDrawUI(false, true, { skipMap: true });
      return;
    }
    if (state.view === "queue") {
      if (state.lastQueueJobState) {
        updateQueueUI(state.lastQueueJobState);
      }
      return;
    }
    if (state.view === "result") {
      if (state.lastResult) {
        const { talhaoNome } = renderResultContent(state.lastResult, {
          source: state.lastResultSource,
          example: state.activeExample
        });
        demoMap.refreshPopup();
        if (els.modal.classList.contains("open")) {
          openModal(state.modalActiveIdx, talhaoNome);
        }
      }
      return;
    }
    if (state.view === "error" && state.lastError) {
      renderErrorContent(state.lastError);
    }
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
    state.examplesLoaded = true;
    renderExamplesList();
    showHome(true);
  } catch (err) {
    state.examples = [];
    state.examplesLoaded = true;
    renderExamplesList();
    showToast(t("home.loadErrorToast"));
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
