// Dev talks to the local API; a production build is same-origin by default
// (reverse-proxied) unless VITE_API_BASE_URL says otherwise.
const API_BASE: string = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? "http://localhost:8000" : "");
const TOKEN_KEY = "outfit_ai_token";

export const AUTH_EXPIRED_EVENT = "outfit-ai:auth-expired";

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string | null) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // storage unavailable (private mode etc.) — the session just won't persist
  }
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/** FastAPI returns `detail` as a string for HTTP errors but as a list of
 *  {loc, msg} objects for validation errors — turn either into readable text. */
function describeDetail(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const msgs = detail
      .map((d) => (d && typeof d.msg === "string" ? d.msg.replace(/^Value error, /, "") : ""))
      .filter(Boolean);
    if (msgs.length) return msgs.join(". ");
  }
  return fallback;
}

const AUTH_PATHS = ["/api/auth/login", "/api/auth/register"];

async function send(path: string, options: { method?: string; body?: unknown; isForm?: boolean } = {}): Promise<Response> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;

  let body: BodyInit | undefined;
  if (options.isForm) {
    body = options.body as FormData;
  } else if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.body);
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, { method: options.method || "GET", headers, body });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }

  if (!res.ok) {
    let message = res.statusText || `Request failed (${res.status})`;
    try {
      message = describeDetail((await res.json()).detail, message);
    } catch {
      // body wasn't JSON
    }
    // A rejected token on a normal request means the session is over: tell
    // the app so it can send the user to sign in instead of showing broken pages.
    if (res.status === 401 && token && !AUTH_PATHS.includes(path)) {
      window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
    }
    throw new ApiError(res.status, message);
  }
  return res;
}

async function request<T>(path: string, options: { method?: string; body?: unknown; isForm?: boolean } = {}): Promise<T> {
  const res = await send(path, options);
  if (res.status === 204) return undefined as T;
  return res.json();
}

export async function fetchBlob(path: string): Promise<Blob> {
  return (await send(path)).blob();
}

export const api = {
  get: <T,>(path: string) => request<T>(path),
  post: <T,>(path: string, body?: unknown) => request<T>(path, { method: "POST", body }),
  patch: <T,>(path: string, body?: unknown) => request<T>(path, { method: "PATCH", body }),
  delete: <T,>(path: string, body?: unknown) => request<T>(path, { method: "DELETE", body }),
  upload: <T,>(path: string, form: FormData) => request<T>(path, { method: "POST", body: form, isForm: true }),
};
