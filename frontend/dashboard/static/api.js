// 공통 fetch 헬퍼 + 에러 표시. 5 페이지가 모두 이 모듈만 사용한다.
// React 등으로 교체할 때 이 모듈만 갈아끼우면 된다.

const API_BASE = ""; // 같은 origin 가정. 다른 origin 사용 시 여기만 수정.

class ApiError extends Error {
  constructor(message, status, body) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

async function request(method, path, { body, formData } = {}) {
  const init = { method, headers: {} };
  if (formData) {
    init.body = formData;
    // FormData 사용 시 Content-Type 헤더는 브라우저가 자동 설정.
  } else if (body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  const url = API_BASE + path;
  let resp;
  try {
    resp = await fetch(url, init);
  } catch (e) {
    throw new ApiError(`network error: ${e.message}`, 0, null);
  }

  let payload = null;
  const text = await resp.text();
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = text;
    }
  }
  if (!resp.ok) {
    const detail =
      payload && typeof payload === "object" ? payload.detail || JSON.stringify(payload) : payload;
    throw new ApiError(`${method} ${path} → ${resp.status}: ${detail}`, resp.status, payload);
  }
  return payload;
}

export const api = {
  // uploads
  listUploads: (params = {}) => request("GET", "/uploads" + queryString(params)),
  getUpload: (id) => request("GET", `/uploads/${id}`),
  getUploadStatus: (id) => request("GET", `/uploads/${id}/status`),
  uploadFile: (file) => {
    const fd = new FormData();
    fd.append("file", file);
    return request("POST", "/uploads", { formData: fd });
  },
  retryUpload: (id) => request("POST", `/uploads/${id}/retry`),

  // review
  listReviewQueue: (params = {}) => request("GET", "/review/queue" + queryString(params)),
  getReviewItem: (id) => request("GET", `/review/queue/${id}`),
  confirmReview: (id, body) => request("POST", `/review/queue/${id}/confirm`, { body }),
  rejectReview: (id, body) => request("POST", `/review/queue/${id}/reject`, { body }),

  // registry
  listDocuments: (params = {}) => request("GET", "/registry/documents" + queryString(params)),
  getDocument: (id) => request("GET", `/registry/documents/${id}`),

  // expiry
  listAlerts: (params = {}) => request("GET", "/expiry/alerts" + queryString(params)),
  listUpcoming: (within_days = 90) =>
    request("GET", `/expiry/upcoming?within_days=${within_days}`),
  adminSweep: () => request("POST", "/admin/sweep"),

  // renewal
  listRenewalTasks: (params = {}) => request("GET", "/renewal/tasks" + queryString(params)),
  getRenewalTask: (id) => request("GET", `/renewal/tasks/${id}`),
  completeRenewalTask: (id, body) =>
    request("POST", `/renewal/tasks/${id}/complete`, { body: body || {} }),
};

function queryString(params) {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "");
  if (!entries.length) return "";
  return "?" + entries.map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`).join("&");
}

// 페이지 상단에 에러 토스트 띄우기. 모든 페이지가 공유.
export function showError(err) {
  const banner = document.getElementById("error-banner");
  if (banner) {
    banner.textContent = err.message || String(err);
    banner.style.display = "block";
    setTimeout(() => (banner.style.display = "none"), 6000);
  } else {
    alert(err.message || err);
  }
  console.error(err);
}

// 공통 안전 호출 래퍼.
export async function safeCall(fn) {
  try {
    return await fn();
  } catch (e) {
    showError(e);
    throw e;
  }
}

// 날짜/숫자 포맷 헬퍼.
export const fmt = {
  date: (s) => (s ? s.substring(0, 10) : "—"),
  datetime: (s) => (s ? s.replace("T", " ").substring(0, 16) : "—"),
  bytes: (n) => {
    if (n == null) return "—";
    if (n < 1024) return `${n} B`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
    return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  },
  days: (n) => (n == null ? "—" : n >= 0 ? `D-${n}` : `만료 +${-n}일`),
};

export { ApiError };
