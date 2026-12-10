// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, AUTH_EXPIRED_EVENT, getToken, setToken } from "./client";

function respond(status: number, body: unknown) {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response(status === 204 ? null : JSON.stringify(body), { status }))
  );
}

// Node 25 ships a non-functional global localStorage that shadows jsdom's, so
// provide a plain in-memory one: same behaviour on every Node version.
function memoryStorage() {
  const data = new Map<string, string>();
  return {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
    removeItem: (k: string) => void data.delete(k),
  };
}

describe("api client", () => {
  beforeEach(() => {
    vi.stubGlobal("localStorage", memoryStorage());
    setToken(null);
  });
  afterEach(() => vi.unstubAllGlobals());

  it("sends the saved token", async () => {
    setToken("abc");
    respond(200, {});
    await api.get("/api/x");
    const init = vi.mocked(fetch).mock.calls[0][1] as RequestInit;
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer abc");
    expect(getToken()).toBe("abc");
  });

  it("turns validation errors into readable text", async () => {
    respond(422, { detail: [{ msg: "Value error, invalid color 'x'" }, { msg: "Field required" }] });
    await expect(api.post("/api/x", {})).rejects.toThrow("invalid color 'x'. Field required");
  });

  it("announces an expired session on 401", async () => {
    setToken("stale");
    respond(401, { detail: "Not authenticated" });
    const heard = vi.fn();
    window.addEventListener(AUTH_EXPIRED_EVENT, heard);
    await expect(api.get("/api/wardrobe/")).rejects.toBeInstanceOf(ApiError);
    expect(heard).toHaveBeenCalledOnce();
    window.removeEventListener(AUTH_EXPIRED_EVENT, heard);
  });

  it("does not treat a wrong password as an expired session", async () => {
    setToken("stale");
    respond(401, { detail: "Incorrect email or password" });
    const heard = vi.fn();
    window.addEventListener(AUTH_EXPIRED_EVENT, heard);
    await expect(api.post("/api/auth/login", {})).rejects.toThrow("Incorrect email or password");
    expect(heard).not.toHaveBeenCalled();
    window.removeEventListener(AUTH_EXPIRED_EVENT, heard);
  });

  it("explains a network failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(api.get("/api/x")).rejects.toThrow("Can't reach the server");
  });
});
