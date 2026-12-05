const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") || "/api/v1";

export const WS_BASE_URL =
  import.meta.env.VITE_WS_BASE_URL?.replace(/\/$/, "") ||
  `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}/api/v1`;

export class ApiError extends Error {
  status: number;
  errorCode: string;
  details?: Record<string, unknown>;

  constructor(
    status: number,
    message: string,
    errorCode = "API_ERROR",
    details?: Record<string, unknown>,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.errorCode = errorCode;
    this.details = details;
  }
}

let authTokenGetter: (() => string | null) | null = null;
let unauthorizedHandler: (() => void) | null = null;

export function registerAuthTokenGetter(getter: () => string | null): void {
  authTokenGetter = getter;
}

export function registerUnauthorizedHandler(handler: () => void): void {
  unauthorizedHandler = handler;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = authTokenGetter ? authTokenGetter() : null;
  const headers = new Headers(options.headers);

  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/auth/login") && !path.startsWith("/auth/demo-login")) {
      unauthorizedHandler?.();
    }
    const raw = await response.json().catch(() => ({}));
    const message =
      raw?.message || raw?.detail?.message || response.statusText || "Request failed";
    const code = raw?.error_code || raw?.detail?.error_code || "HTTP_ERROR";
    throw new ApiError(response.status, message, code, raw?.details);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}
