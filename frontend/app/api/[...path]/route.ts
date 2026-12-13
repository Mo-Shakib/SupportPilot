import { NextRequest, NextResponse } from "next/server";

const backend = (
  process.env.API_URL ||
  process.env.NEXT_PUBLIC_API_URL ||
  "http://127.0.0.1:8000"
).replace(/\/+$/, "");
const cookie = "supportpilot_session";

async function handle(
  req: NextRequest,
  { params }: { params: Promise<{ path: string[] }> },
) {
  const { path } = await params;
  const route = path.join("/");
  const error = (detail: string, status: number) =>
    NextResponse.json({ detail }, { status });
  if (path.some((p) => !/^[a-z0-9-]+$/.test(p))) return error("Not found", 404);
  const origin = req.headers.get("origin");
  if (
    req.method !== "GET" &&
    origin &&
    (!URL.canParse(origin) || new URL(origin).host !== req.headers.get("host"))
  ) {
    return error("Invalid request origin", 403);
  }
  if (route === "logout" && req.method === "POST") {
    const out = NextResponse.json({ ok: true });
    out.cookies.delete(cookie);
    return out;
  }
  const login = route === "login" && req.method === "POST";
  const token = req.cookies.get(cookie)?.value;
  if (!login && !token) return error("Sign in to continue", 401);
  const url = login
    ? "/auth/login"
    : route === "me"
      ? "/auth/me"
      : "/api/" + route;
  try {
    const res = await fetch(backend + url + req.nextUrl.search, {
      method: req.method,
      cache: "no-store",
      redirect: "error",
      headers: {
        "Content-Type": "application/json",
        ...(!login ? { Authorization: "Bearer " + token } : {}),
      },
      body: req.method === "GET" ? undefined : await req.text(),
    });
    const data = await res.json();
    const out = NextResponse.json(
      login && res.ok ? { role: data.role } : data,
      { status: res.status, headers: { "Cache-Control": "private, no-store" } },
    );
    if (login && res.ok)
      out.cookies.set(cookie, data.access_token, {
        httpOnly: true,
        sameSite: "lax",
        secure: req.nextUrl.protocol === "https:",
        maxAge: data.expires_in,
        path: "/",
      });
    if (res.status === 401) out.cookies.delete(cookie);
    return out;
  } catch {
    return error(
      process.env.VERCEL
        ? "The API is unavailable. The demo may be waking up. Try again in a minute."
        : "Cannot reach the SupportPilot API. Check that the backend is running.",
      502,
    );
  }
}
export { handle as GET, handle as POST };
