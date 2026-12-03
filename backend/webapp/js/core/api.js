import { state } from "./state.js";

// kind: "error" (normal), "maintenance" (site is locked), "outage" (server unreachable / gateway error)
export class ApiError extends Error {
  constructor(message, { status = 0, kind = "error" } = {}) {
    super(message);
    this.status = status;
    this.kind = kind;
  }
}

let lastOutageEvent = 0;
function announce(name, detail) {
  window.dispatchEvent(new CustomEvent(name, { detail }));
}
function announceOutage() {
  const now = Date.now();
  if (now - lastOutageEvent < 1500) return; // one event per burst of failures
  lastOutageEvent = now;
  announce("zyravex:outage");
}

// Thin fetch wrapper: adds the bearer token, parses JSON, throws readable errors.
export async function api(path, method = "GET", body, raw = false) {
  const session = state.token;
  const headers = session ? { Authorization: "Bearer " + session } : {};
  if (body !== undefined && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(path, { method, headers, body, cache: "no-store", redirect: "error" });
  } catch {
    announceOutage();
    throw new ApiError("We can’t reach Zyravex right now. Check your connection and try again.", { kind: "outage" });
  }
  if (response.ok && raw) return response;
  if (response.status === 204) return;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && session && state.token === session) {
      window.dispatchEvent(new Event("zyravex:unauthorized"));
    }
    if (response.status === 503 && data?.maintenance) {
      announce("zyravex:maintenance", { message: data.detail });
      throw new ApiError(data.detail || "Zyravex is in maintenance.", { status: 503, kind: "maintenance" });
    }
    if ([502, 503, 504].includes(response.status)) {
      announceOutage();
      throw new ApiError("This part of Zyravex is unavailable right now. Please try again shortly.", { status: response.status, kind: "outage" });
    }
    const detail = data?.detail;
    throw new ApiError(typeof detail === "string" ? detail : Array.isArray(detail)
      ? detail.map(x => x.loc.at(-1) + ": " + x.msg).join(" · ")
      : "Request failed (HTTP " + response.status + ").", { status: response.status });
  }
  return data;
}
