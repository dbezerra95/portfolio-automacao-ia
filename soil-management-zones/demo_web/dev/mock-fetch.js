// Interceptor de fetch para o modo de teste local (?mock=1)
// Nunca é importado sem ?mock=1 na URL.

import { extractPolygonGeometry, geodesicAreaHa } from "../js/geo.js";

const RESULT_FILES = {
  uniform: "./dev/fixtures/result-cristalina.json",
  cristalina: "./dev/fixtures/result-cristalina.json",
  "2zones": "./dev/fixtures/result-brasilia.json",
  brasilia: "./dev/fixtures/result-brasilia.json",
  "3zones": "./dev/fixtures/result-cristalina-norte.json",
  "cristalina-norte": "./dev/fixtures/result-cristalina-norte.json"
};

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8" }
  });
}

export function installMockFetch(urlParams) {
  const realFetch = window.fetch.bind(window);
  let scenario = urlParams.get("mock_scenario") || "3zones";
  const jobs = new Map();
  let seq = 1;

  async function loadFixture(path) {
    const res = await realFetch(path);
    return res.json();
  }

  window.__mockApi = {
    setScenario: (next) => {
      scenario = next;
    },
    getScenario: () => scenario
  };

  window.fetch = async (input, init = {}) => {
    const urlStr = typeof input === "string" ? input : input?.url || "";
    const parsed = new URL(urlStr, window.location.origin);
    const path = parsed.pathname;

    if (path !== "/healthz" && !path.startsWith("/api/")) {
      return realFetch(input, init);
    }

    if (path === "/healthz") {
      return jsonResponse({ ok: true }, 200);
    }

    if (path === "/api/examples" && (!init.method || init.method === "GET")) {
      const data = await loadFixture("./dev/fixtures/examples.json");
      return jsonResponse(data, 200);
    }

    if (path.startsWith("/api/examples/") && (!init.method || init.method === "GET")) {
      const id = decodeURIComponent(path.replace("/api/examples/", ""));
      const file = RESULT_FILES[id];
      if (!file) {
        return jsonResponse({ erro: "exemplo_nao_encontrado", detalhe: "Exemplo não encontrado." }, 404);
      }
      const data = await loadFixture(file);
      return jsonResponse(data, 200);
    }

    if (path === "/api/jobs" && init.method === "POST") {
      let body = {};
      try {
        body = JSON.parse(init.body || "{}");
      } catch {
        return jsonResponse({ erro: "poligono_invalido", detalhe: "JSON inválido no corpo." }, 400);
      }

      if (scenario === "invalid") {
        return jsonResponse(
          { erro: "poligono_invalido", detalhe: "O contorno informado tem menos de 3 vértices ou autointerseção." },
          400
        );
      }
      if (scenario === "area") {
        return jsonResponse({ erro: "area_acima_limite", area_ha: 234.6, limite_ha: 200 }, 400);
      }
      if (scenario === "rate") {
        return jsonResponse({ erro: "limite_por_hora", retry_after_s: 2520 }, 429);
      }
      if (scenario === "queue_full") {
        return jsonResponse({ erro: "fila_cheia" }, 503);
      }
      if (scenario === "sat") {
        return jsonResponse({ erro: "satelite_indisponivel" }, 503);
      }

      const geom = extractPolygonGeometry(body.poligono);
      const ring = geom?.coordinates?.[0];
      if (!geom || geom.type !== "Polygon" || !ring || ring.length < 4) {
        return jsonResponse(
          { erro: "poligono_invalido", detalhe: "Envie um polígono GeoJSON fechado com pelo menos 3 vértices." },
          400
        );
      }

      const areaHa = geodesicAreaHa(ring);
      if (areaHa > 200) {
        return jsonResponse(
          { erro: "area_acima_limite", area_ha: Number(areaHa.toFixed(1)), limite_ha: 200 },
          400
        );
      }

      const jobId = `mock-job-${seq++}`;
      if (scenario === "cache") {
        jobs.set(jobId, { pollCount: 99, scenario: "3zones" });
        return jsonResponse({ job_id: jobId, cache: true }, 200);
      }

      jobs.set(jobId, { pollCount: 0, scenario });
      return jsonResponse({ job_id: jobId, posicao: 2 }, 202);
    }

    if (path.startsWith("/api/jobs/") && (!init.method || init.method === "GET")) {
      const jobId = decodeURIComponent(path.replace("/api/jobs/", ""));
      const job = jobs.get(jobId);
      if (!job) {
        return jsonResponse({ erro: "job_nao_encontrado" }, 404);
      }

      job.pollCount += 1;
      const step = job.pollCount;

      if (job.scenario === "job_fail" && step >= 2) {
        return jsonResponse({
          status: "failed",
          posicao: 0,
          etapa: "buscar_imagens",
          eta_s: 0,
          erro: {
            codigo: "satelite_indisponivel",
            mensagem: "O catálogo público Sentinel-2 não respondeu durante a busca de cenas."
          }
        });
      }

      if (step === 1) {
        return jsonResponse({ status: "queued", posicao: 2, etapa: null, eta_s: 100 });
      }
      if (step === 2) {
        return jsonResponse({ status: "queued", posicao: 1, etapa: null, eta_s: 70 });
      }
      if (step === 3) {
        return jsonResponse({ status: "running", posicao: 0, etapa: "buscar_imagens", eta_s: 52 });
      }
      if (step === 4) {
        return jsonResponse({ status: "running", posicao: 0, etapa: "calcular_safras", eta_s: 36 });
      }
      if (step === 5) {
        return jsonResponse({ status: "running", posicao: 0, etapa: "persistencia", eta_s: 18 });
      }
      if (step === 6) {
        return jsonResponse({ status: "running", posicao: 0, etapa: "pontos", eta_s: 8 });
      }

      const resultFile = RESULT_FILES[job.scenario] || RESULT_FILES["3zones"];
      const resultado = await loadFixture(resultFile);
      return jsonResponse({
        status: "done",
        posicao: 0,
        etapa: "pontos",
        eta_s: 0,
        resultado
      });
    }

    return realFetch(input, init);
  };
}
