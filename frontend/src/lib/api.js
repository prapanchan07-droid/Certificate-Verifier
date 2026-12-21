export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/+$/, "");

export function isAbortError(error) {
  return error?.name === "AbortError";
}

/**
 * Coordinates sequential async requests so starting a new run or cancelling
 * aborts any in-flight fetch and prevents stale responses from updating state.
 */
export function createLatestRequestController() {
  let latestRequestId = 0;
  let activeController = null;

  return {
    begin() {
      if (activeController) {
        activeController.abort();
      }
      latestRequestId += 1;
      const requestId = latestRequestId;
      const controller = new AbortController();
      activeController = controller;

      return {
        requestId,
        signal: controller.signal,
        isCurrent() {
          return requestId === latestRequestId && !controller.signal.aborted;
        },
        finish() {
          if (activeController === controller) {
            activeController = null;
          }
        },
      };
    },

    cancel() {
      latestRequestId += 1;
      if (activeController) {
        activeController.abort();
        activeController = null;
      }
    },

    get currentId() {
      return latestRequestId;
    },
  };
}

async function parseErrorDetail(response, fallbackMessage) {
  try {
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      const payload = await response.json();
      if (payload?.detail) return `${fallbackMessage}: ${payload.detail}`;
    }
  } catch {
    // Ignore parse errors and use fallback message
  }
  return fallbackMessage;
}

async function createHttpError(response, fallbackMessage) {
  const err = new Error(await parseErrorDetail(response, fallbackMessage));
  err.status = response.status;
  return err;
}

export async function verifyCertificate(file, docType = "sslc", { signal } = {}) {
  const formData = new FormData();
  formData.append("file", file);
  const endpoint = `${API_BASE_URL}/api/academic/${docType.toLowerCase()}`;
  const response = await fetch(endpoint, {
    method: "POST",
    body: formData,
    signal,
  });
  if (!response.ok) {
    throw await createHttpError(response, `Failed (${response.status})`);
  }
  return response.json();
}

export async function downloadReport(results, { signal } = {}) {
  const endpoint = `${API_BASE_URL}/api/report`;
  const response = await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(results),
    signal,
  });
  if (!response.ok) {
    throw await createHttpError(response, "Report generation failed");
  }
  return response.blob();
}

export async function fetchSystemHealth({ signal } = {}) {
  const endpoint = `${API_BASE_URL}/`;
  const mode = API_BASE_URL ? "direct" : "proxy";

  const response = await fetch(endpoint, {
    method: "GET",
    signal,
  });

  const contentType = response.headers.get("content-type") || "";
  if (!response.ok) {
    throw new Error(`Health check failed (${response.status})`);
  }
  if (!contentType.includes("application/json")) {
    return {
      online: false,
      mode,
      proxyHtmlDetected: true,
      data: null,
    };
  }

  const data = await response.json();
  return {
    online: data?.status === "ok",
    mode,
    proxyHtmlDetected: false,
    data,
  };
}

export async function createSimulationSession(docType = "sslc", { signal } = {}) {
  const response = await fetch(`${API_BASE_URL}/api/simulation/scanner/sessions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ doc_type: docType.toLowerCase() }),
    signal,
  });
  if (!response.ok) {
    throw await createHttpError(
      response,
      `Simulation session failed (${response.status})`
    );
  }
  return response.json();
}

export async function runSimulationStep1(sessionId, { signal } = {}) {
  const response = await fetch(
    `${API_BASE_URL}/api/simulation/scanner/sessions/${encodeURIComponent(sessionId)}/imaging/step-1`,
    { method: "POST", signal }
  );
  if (!response.ok) {
    throw await createHttpError(response, `Step 1 failed (${response.status})`);
  }
  return response.json();
}

export async function runSimulationStep2(sessionId, file, { signal } = {}) {
  const formData = new FormData();
  formData.append("file", file);
  const response = await fetch(
    `${API_BASE_URL}/api/simulation/scanner/sessions/${encodeURIComponent(sessionId)}/imaging/step-2`,
    { method: "POST", body: formData, signal }
  );
  if (!response.ok) {
    throw await createHttpError(response, `Step 2 failed (${response.status})`);
  }
  return response.json();
}

export async function runSimulationStep3(sessionId, { signal } = {}) {
  const response = await fetch(
    `${API_BASE_URL}/api/simulation/scanner/sessions/${encodeURIComponent(sessionId)}/imaging/step-3`,
    { method: "POST", signal }
  );
  if (!response.ok) {
    throw await createHttpError(response, `Step 3 failed (${response.status})`);
  }
  return response.json();
}
