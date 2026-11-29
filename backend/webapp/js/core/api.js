import { state } from "./state.js";

// Thin fetch wrapper: adds the bearer token, parses JSON, throws readable errors.
export async function api(path, method = "GET", body, raw = false) {
  const session = state.token;
  const headers = session ? { Authorization: "Bearer " + session } : {};
  if (body !== undefined && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  const response = await fetch(path, { method, headers, body, cache: "no-store", redirect: "error" });
  if (response.ok && raw) return response;
  if (response.status === 204) return;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && session && state.token === session) {
      window.dispatchEvent(new Event("zyravex:unauthorized"));
    }
    const detail = data?.detail;
    throw new Error(typeof detail === "string" ? detail : Array.isArray(detail)
      ? detail.map(x => x.loc.at(-1) + ": " + x.msg).join(" · ")
      : "Request failed (HTTP " + response.status + ").");
  }
  return data;
}
