import { API_URL } from "./api";

type AuthResult = boolean | { mfa_required: true; email: string };

/** Detailed outcome used by the login screen to show precise, localized messages. */
export type AuthOutcome =
  | { kind: "ok" }
  | { kind: "mfa" }
  | { kind: "error"; status: number };

/**
 * Same endpoints and cookie-based session as `loginOrRegister`, but exposes the HTTP status
 * so the UI can map it to a localized message. Credentials are only sent in the request body
 * and are never persisted client-side (the session lives in HttpOnly cookies set by the API).
 */
export async function authenticate(mode: "login" | "register", email: string, password: string, sector?: string): Promise<AuthOutcome> {
  const response =
    mode === "register"
      ? await fetch(`${API_URL}/api/auth/register`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "include",
          body: JSON.stringify(sector ? { email, password, business_sector: sector } : { email, password }),
        })
      : await fetch(`${API_URL}/api/auth/login`, {
          method: "POST",
          headers: { "Content-Type": "application/x-www-form-urlencoded" },
          credentials: "include",
          body: new URLSearchParams({ username: email, password }),
        });
  if (!response.ok) return { kind: "error", status: response.status };
  if (mode === "login") {
    const data = await response.json().catch(() => null);
    if (data?.mfa_required) return { kind: "mfa" };
  }
  return { kind: "ok" };
}

export async function verifyMfaCode(email: string, code: string): Promise<{ ok: boolean; status: number }> {
  const response = await fetch(`${API_URL}/api/auth/mfa/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify({ email, code }),
  });
  return { ok: response.ok, status: response.status };
}

export async function loginOrRegister(mode: string, email: string, password: string): Promise<AuthResult> {
  if (mode === "register") {
    const response = await fetch(`${API_URL}/api/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ email, password }),
    });
    return response.ok;
  }

  const response = await fetch(`${API_URL}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    credentials: "include",
    body: new URLSearchParams({ username: email, password }),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) return false;
  if (data?.mfa_required) return { mfa_required: true, email };
  return true;
}

export async function verifyMfa(email: string, code: string): Promise<boolean> {
  const response = await fetch(`${API_URL}/api/auth/mfa/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify({ email, code }),
  });
  return response.ok;
}

export async function refresh(): Promise<boolean> {
  try {
    const response = await fetch(`${API_URL}/api/auth/refresh`, {
      method: "POST",
      credentials: "include",
    });
    return response.ok;
  } catch {
    return false;
  }
}

export async function logout(): Promise<boolean> {
  const response = await fetch(`${API_URL}/api/auth/logout`, { method: "POST", credentials: "include" });
  return response.ok;
}

export async function authedFetch(url: string, options: RequestInit = {}): Promise<Response> {
  let response = await fetch(url, { ...options, credentials: "include" });
  if (response.status === 401) {
    const refreshed = await refresh();
    if (refreshed) response = await fetch(url, { ...options, credentials: "include" });
  }
  return response;
}
