// Cliente HTTP fiel ao CONTRATO-API.md (mesma origem)

export class ApiError extends Error {
  constructor(status, payload = {}) {
    const code = payload.erro || payload.codigo || `http_${status}`;
    super(payload.mensagem || payload.detalhe || code);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.payload = payload;
  }
}

async function parseJsonSafe(res) {
  const text = await res.text();
  if (!text) return {};
  try {
    return JSON.parse(text);
  } catch {
    return { detalhe: text };
  }
}

function sleep(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Abortado", "AbortError"));
      return;
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      clearTimeout(timer);
      reject(new DOMException("Abortado", "AbortError"));
    };
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

export async function fetchExamples(signal) {
  let res;
  try {
    res = await fetch("/api/examples", { signal });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw new ApiError(503, { erro: "satelite_indisponivel" });
  }
  const data = await parseJsonSafe(res);
  if (!res.ok) throw new ApiError(res.status, data);
  return data;
}

export async function fetchExampleResult(id, signal) {
  let res;
  try {
    res = await fetch(`/api/examples/${encodeURIComponent(id)}`, { signal });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw new ApiError(503, { erro: "satelite_indisponivel" });
  }
  const data = await parseJsonSafe(res);
  if (!res.ok) throw new ApiError(res.status, data);
  return data;
}

export async function submitJob(poligono, nomeTalhao, signal) {
  const body = { poligono };
  if (nomeTalhao) body.nome_talhao = nomeTalhao;

  let res;
  try {
    res = await fetch("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal
    });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw new ApiError(503, { erro: "satelite_indisponivel" });
  }

  const data = await parseJsonSafe(res);
  if (!res.ok) {
    throw new ApiError(res.status, data);
  }
  return {
    cached: res.status === 200 || Boolean(data.cache),
    jobId: data.job_id,
    posicao: data.posicao ?? 1,
    raw: data
  };
}

export async function fetchJobStatus(jobId, signal) {
  let res;
  try {
    res = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`, { signal });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw new ApiError(503, { erro: "satelite_indisponivel" });
  }
  const data = await parseJsonSafe(res);
  if (!res.ok) throw new ApiError(res.status, data);
  return data;
}

/**
 * Polling de /api/jobs/{job_id} começando em 2 s com backoff suave quando não há
 * progresso e backoff exponencial em erros transitórios (até 3 falhas seguidas).
 */
export async function pollJob(
  jobId,
  { onUpdate, signal, baseIntervalMs = 2000, maxIntervalMs = 6000 } = {}
) {
  let intervalMs = baseIntervalMs;
  let lastSig = "";
  let consecutiveErrors = 0;

  while (true) {
    if (signal?.aborted) {
      throw new DOMException("Abortado", "AbortError");
    }

    let job;
    try {
      job = await fetchJobStatus(jobId, signal);
      consecutiveErrors = 0;
    } catch (err) {
      if (err.name === "AbortError") throw err;
      consecutiveErrors += 1;
      if (consecutiveErrors >= 3) {
        throw err instanceof ApiError
          ? err
          : new ApiError(503, { erro: "satelite_indisponivel" });
      }
      const errWait = Math.min(8000, baseIntervalMs * Math.pow(2, consecutiveErrors - 1));
      await sleep(errWait, signal);
      continue;
    }

    onUpdate?.(job);

    if (job.status === "done") {
      return job.resultado;
    }

    if (job.status === "failed") {
      throw new ApiError(503, {
        erro: job.erro?.codigo || "satelite_indisponivel",
        codigo: job.erro?.codigo,
        mensagem: job.erro?.mensagem
      });
    }

    const sig = `${job.status}|${job.posicao}|${job.etapa}`;
    if (sig !== lastSig) {
      lastSig = sig;
      intervalMs = baseIntervalMs;
    } else {
      intervalMs = Math.min(maxIntervalMs, Math.round(intervalMs * 1.25));
    }

    await sleep(intervalMs, signal);
  }
}
