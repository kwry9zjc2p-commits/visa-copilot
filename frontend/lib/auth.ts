import { API_URL } from "./api";

type AuthResult = boolean | { mfa_required: true; email: string };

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

export async function logout(): Promise<void> {
  await fetch(`${API_URL}/api/auth/logout`, { method: "POST", credentials: "include" });
}

export async function authedFetch(url: string, options: RequestInit = {}): Promise<Response> {
  let response = await fetch(url, { ...options, credentials: "include" });
  if (response.status === 401) {
    const refreshed = await refresh();
    if (refreshed) response = await fetch(url, { ...options, credentials: "include" });
  }
  return response;
}
