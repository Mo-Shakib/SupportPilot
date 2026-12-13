"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  createContext,
  useContext,
  useEffect,
  useState,
  type FormEvent,
} from "react";
import {
  Inbox,
  ChartColumn,
  BookOpen,
  LogOut,
  ChevronDown,
  ArrowRight,
  Eye,
  EyeOff,
  LoaderCircle,
} from "lucide-react";
import { api, type Profile } from "@/lib/api";

const Session = createContext<Profile | null>(null);
export function useUser() {
  return useContext(Session)!;
}

function Brand() {
  return (
    <span className="brand">
      <svg aria-hidden viewBox="0 0 40 40" width="33" height="33">
        <rect width="40" height="40" rx="12" fill="var(--accent)" />
        <path fill="#fff" d="M6 19 34 7 23 34l-5-10 9-11-12 9z" />
        <path fill="#ffb69b" d="m15 22 1 9 3-5-1-2 9-11z" />
      </svg>
      SupportPilot
    </span>
  );
}

function Login({
  onLogin,
  initialError,
}: {
  onLogin: () => Promise<void>;
  initialError: string;
}) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(initialError),
    [show, setShow] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api("login", Object.fromEntries(new FormData(e.currentTarget)));
      await onLogin();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="login">
      <section>
        <Brand />
        <form onSubmit={submit} className="stack">
          <div>
            <h1>Sign in</h1>
            <p className="muted mt-2">Access your support workspace.</p>
          </div>
          <label>
            Workspace
            <input
              required
              name="tenant"
              defaultValue="shopnova"
              autoComplete="organization"
            />
          </label>
          <label>
            Email address
            <input
              required
              name="email"
              type="email"
              placeholder="agent@shopnova.example"
              autoComplete="username"
            />
          </label>
          <label>
            Password
            <div className="relative">
              <input
                name="password"
                className="pr-12"
                type={show ? "text" : "password"}
                required
                autoComplete="current-password"
              />
              <button
                className="eye"
                type="button"
                aria-label={show ? "Hide password" : "Show password"}
                onClick={() => setShow(!show)}
              >
                {show ? <EyeOff /> : <Eye />}
              </button>
            </div>
          </label>
          {error && <p role="alert">{error}</p>}
          <button className="btn primary big" disabled={busy}>
            Sign in{" "}
            {busy ? <LoaderCircle className="animate-spin" /> : <ArrowRight />}
          </button>
        </form>
      </section>
      <aside aria-hidden>
        <svg viewBox="0 0 660 830" preserveAspectRatio="xMidYMid slice">
          <defs>
            <linearGradient id="sky" x2="0.2" y2="1">
              <stop stopColor="#ffded0" />
              <stop offset="1" stopColor="#fff8e9" />
            </linearGradient>
            <linearGradient id="sun" x2="0" y2="1">
              <stop stopColor="#ffa477" />
              <stop offset="1" stopColor="#ffdfbd" />
            </linearGradient>
            <linearGradient id="wing" x2=".9" y2=".6">
              <stop stopColor="#ff8760" />
              <stop offset="1" stopColor="#f04d20" />
            </linearGradient>
          </defs>
          <rect width="660" height="830" fill="url(#sky)" />
          <circle cx="385" cy="550" r="238" fill="url(#sun)" />
          <g stroke="white" fill="none" opacity=".55">
            {[275, 315, 360, 410, 465, 525, 590].map((r) => (
              <circle key={r} cx="385" cy="550" r={r} />
            ))}
          </g>
          <path
            d="M-40 675C165 733 361 523 235 514S171 700 352 424"
            stroke="#bc4827"
            strokeWidth="2"
            fill="none"
            strokeDasharray="7 8"
          />
          <path
            d="M-10 590C128 590 265 762 468 600Q570 521 710 566V850H-10"
            fill="#ffcfaa"
          />
          <path d="M-10 710Q190 529 430 675T710 692V850H-10" fill="#ffa879" />
          <path d="M-10 770Q210 840 431 715T700 653V850H-10" fill="#ee7851" />
          <g transform="translate(163 203) rotate(-6 150 140)">
            <path fill="#b83615" d="M130 157 154 279 350 22Z" />
            <path fill="#d44720" d="M154 279 174 187 350 22Z" />
            <path fill="url(#wing)" d="M-10 114 350 22 130 157Z" />
            <path fill="#fff8ec" d="M130 157 350 22 174 187 154 279Z" />
            <path fill="url(#wing)" d="M174 187 350 22 264 291Z" />
          </g>
        </svg>
      </aside>
    </main>
  );
}

const nav = [
  { name: "Tickets", href: "/", icon: Inbox },
  { name: "Analytics", href: "/analytics", icon: ChartColumn },
  { name: "Knowledge base", href: "/knowledge", icon: BookOpen },
];
export default function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [user, setUser] = useState<Profile | null>(),
    [error, setError] = useState(""),
    [open, setOpen] = useState(false);
  async function profile() {
    const person = await api<Profile>("me");
    setUser(person);
    setError("");
  }
  useEffect(() => {
    const signOut = () => {
      setUser(null);
      setOpen(false);
    };
    window.addEventListener("signed-out", signOut);
    profile().catch((e) => {
      if (
        e.message !== "Sign in to continue" &&
        e.message !== "Invalid or missing credentials"
      )
        setError(e.message);
      setUser(null);
    });
    return () => window.removeEventListener("signed-out", signOut);
  }, []);
  useEffect(() => {
    setOpen(false);
  }, [path]);
  if (user === undefined)
    return (
      <div className="center">
        <Brand />
      </div>
    );
  if (!user) return <Login onLogin={profile} initialError={error} />;
  return (
    <Session.Provider value={user}>
      <header className="mast">
        <div className="wrap mast-inner">
          <Link href="/">
            <Brand />
          </Link>
          <nav>
            {nav.map(({ href, name, icon: Icon }) => (
              <Link
                key={href}
                href={href}
                aria-current={
                  (
                    href === "/"
                      ? path === "/" || path.startsWith("/tickets/")
                      : path === href
                  )
                    ? "page"
                    : undefined
                }
              >
                <Icon />
                {name}
              </Link>
            ))}
          </nav>
          <div className="relative ml-auto">
            <button
              className="identity"
              onClick={() => setOpen(!open)}
              aria-expanded={open}
            >
              <span className="avatar">
                {user.tenant.slice(0, 1)}
                {user.role.slice(0, 1).toUpperCase()}
              </span>
              <span className="text-left font-semibold">
                {user.tenant}
                <small className="capitalize block">{user.role}</small>
              </span>
              <ChevronDown />
            </button>
            {open && (
              <>
                <button
                  className="fixed inset-0 z-10 cursor-default"
                  aria-label="Close menu"
                  onClick={() => setOpen(false)}
                />
                <div className="menu panel">
                  <p>{user.email}</p>
                  <button
                    className="btn w-full"
                    onClick={async () => {
                      await api("logout", {});
                      setOpen(false);
                      setUser(null);
                    }}
                  >
                    <LogOut />
                    Sign out
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      </header>
      <main className="wrap main">{children}</main>
    </Session.Provider>
  );
}
