const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.split("; ").find((row) => row.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.split("=")[1]) : null;
}

export async function ensureCsrf(): Promise<string> {
  const existing = readCookie("eventora_csrf");
  if (existing) return existing;
  const response = await fetch(`${API_URL}/api/v1/auth/csrf`, { credentials: "include" });
  const data = await response.json();
  return data.csrf_token as string;
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    headers.set("X-CSRF-Token", await ensureCsrf());
  }
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers,
    credentials: "include",
  });
  if (response.status === 204) {
    return undefined as T;
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new ApiError(response.status, data.code ?? "error", data.message ?? data.detail ?? "Request failed");
  }
  return data as T;
}

export async function apiForm<T>(
  path: string,
  body: FormData,
  extraHeaders: Record<string, string> = {},
  method = "POST",
): Promise<T> {
  const headers = new Headers(extraHeaders);
  headers.set("X-CSRF-Token", await ensureCsrf());
  const response = await fetch(`${API_URL}${path}`, {
    method,
    headers,
    body,
    credentials: "include",
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new ApiError(response.status, data.code ?? "error", data.message ?? data.detail ?? "Request failed");
  }
  return data as T;
}

export async function apiText(path: string): Promise<string> {
  const response = await fetch(`${API_URL}${path}`, { credentials: "include" });
  const text = await response.text();
  if (!response.ok) {
    throw new ApiError(response.status, "error", "Request failed");
  }
  return text;
}

export async function apiBlob(path: string, options: RequestInit = {}): Promise<Blob> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers = new Headers(options.headers);
  if (options.body) headers.set("Content-Type", "application/json");
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    headers.set("X-CSRF-Token", await ensureCsrf());
  }
  const response = await fetch(`${API_URL}${path}`, { ...options, headers, credentials: "include" });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new ApiError(response.status, data.code ?? "error", data.message ?? "Request failed");
  }
  return response.blob();
}

export function saveBlob(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
