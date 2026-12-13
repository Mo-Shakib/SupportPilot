"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  Plus,
  RefreshCw,
  Search,
  SlidersHorizontal,
  ChevronDown,
  ChevronRight,
  ChevronLeft,
  Inbox,
  LoaderCircle,
} from "lucide-react";
import {
  tickets,
  api,
  categories,
  type Ticket,
  type Customer,
} from "@/lib/api";
import { useUser } from "./Shell";
import {
  Category,
  Confidence,
  Decision,
  ErrorPanel,
  Loading,
  Modal,
  Priority,
  Status,
  statuses,
  useData,
} from "./Common";

function NewTicket({ close }: { close: () => void }) {
  const { data, error, refresh } = useData<Customer[]>("customers");
  const [busy, setBusy] = useState(false),
    [issue, setIssue] = useState("");
  const router = useRouter();
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setIssue("");
    const values = Object.fromEntries(new FormData(e.currentTarget));
    try {
      const ticket = await api<Ticket>("tickets", {
        ...values,
        customer_id: Number(values.customer_id) || null,
      });
      router.push("/tickets/" + ticket.id);
    } catch (e) {
      setIssue((e as Error).message);
      setBusy(false);
    }
  }
  return (
    <Modal title="New ticket" close={close}>
      {error ? (
        <ErrorPanel message={error} retry={refresh} />
      ) : !data ? (
        <Loading />
      ) : (
        <form onSubmit={submit} className="stack">
          <div className="grid grid-cols-2 gap-4">
            <label>
              Customer
              <select name="customer_id">
                <option value="">Guest</option>
                {data.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Channel
              <select name="channel">
                <option value="web">Web</option>
                <option value="email">Email</option>
                <option value="chat">Chat</option>
              </select>
            </label>
          </div>
          <label>
            Subject
            <input
              name="subject"
              required
              maxLength={200}
              placeholder="What does the customer need?"
            />
          </label>
          <label>
            Message
            <textarea
              name="body"
              placeholder="Enter a fictional support request…"
              required
              rows={5}
              maxLength={5000}
            />
          </label>
          {issue && <p role="alert">{issue}</p>}
          <div className="actions">
            <button type="button" className="btn" onClick={close}>
              Cancel
            </button>
            <button className="btn primary" disabled={busy}>
              {busy && <LoaderCircle className="animate-spin" />}Create ticket
            </button>
          </div>
        </form>
      )}
    </Modal>
  );
}

const pageSize = 10;
export default function TicketQueue() {
  const user = useUser(),
    router = useRouter();
  const [rows, setRows] = useState<Ticket[]>(),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true);
  const [status, setStatus] = useState("all"),
    [category, setCategory] = useState(""),
    [query, setQuery] = useState(""),
    [page, setPage] = useState(0),
    [create, setCreate] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  async function load() {
    setLoading(true);
    setError("");
    try {
      const records = await tickets();
      // Pin requests that are waiting for a reviewer, keeping ticket order within each group.
      setRows(
        records.sort(
          (a, b) =>
            Number(b.status === "waiting_human") -
            Number(a.status === "waiting_human"),
        ),
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    load();
    function shortcut(e: KeyboardEvent) {
      if (
        e.key === "/" &&
        !document.querySelector("dialog[open]") &&
        e.target !== input.current
      ) {
        e.preventDefault();
        input.current?.focus();
      }
    }
    document.addEventListener("keydown", shortcut);
    return () => document.removeEventListener("keydown", shortcut);
  }, []);
  const visible = (rows || []).filter(
    (t) =>
      (!category || (t.category || "unclassified") === category) &&
      [t.subject, t.customer_name, "#" + t.id, t.channel]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  const filtered = visible.filter(
    (t) => status === "all" || t.status === status,
  );
  const start =
    Math.min(page, Math.max(0, Math.ceil(filtered.length / pageSize) - 1)) *
    pageSize;
  const shown = filtered.slice(start, start + pageSize);
  const tabs = { all: "All tickets", ...statuses };
  return (
    <>
      <div className="topline">
        <h1>Ticket queue</h1>
        <div className="flex gap-2">
          <button
            className="btn square"
            disabled={loading}
            aria-label="Refresh tickets"
            title="Refresh tickets"
            onClick={load}
          >
            <RefreshCw className={loading ? "animate-spin" : ""} />
          </button>
          {user.role !== "viewer" && (
            <button className="btn primary" onClick={() => setCreate(true)}>
              <Plus />
              New ticket
            </button>
          )}
        </div>
      </div>
      {error ? (
        <ErrorPanel message={error} retry={load} />
      ) : !rows ? (
        <Loading />
      ) : (
        <>
          <div className="tabs">
            {Object.entries(tabs).map(([key, label]) => {
              const count =
                key === "all"
                  ? visible.length
                  : visible.filter((t) => t.status === key).length;
              return key === "triaged" && !count ? null : (
                <button
                  key={key}
                  aria-pressed={key === status}
                  onClick={() => {
                    setStatus(key);
                    setPage(0);
                  }}
                >
                  {label}
                  <span>{count}</span>
                </button>
              );
            })}
          </div>
          <section className="panel queue">
            <div className="toolbar">
              <div className="search">
                <Search />
                <input
                  ref={input}
                  type="search"
                  value={query}
                  aria-label="Search tickets"
                  placeholder="Search tickets…"
                  onChange={(e) => {
                    setQuery(e.target.value);
                    setPage(0);
                  }}
                />
                {!query && <kbd>/</kbd>}
              </div>
              <div className="filter">
                <SlidersHorizontal />
                <select
                  aria-label="Filter by category"
                  value={category}
                  onChange={(e) => {
                    setCategory(e.target.value);
                    setPage(0);
                  }}
                >
                  <option value="">All categories</option>
                  {[...categories, "unclassified"].map((c) => (
                    <option key={c} value={c}>
                      {c[0].toUpperCase() + c.slice(1)}
                    </option>
                  ))}
                </select>
                <ChevronDown />
              </div>
            </div>
            <table>
              <thead>
                <tr>
                  <th>Ticket</th>
                  <th>Category</th>
                  <th>Priority</th>
                  <th>Status</th>
                  <th>Confidence</th>
                  <th>Decision</th>
                  <th aria-label="Open" />
                </tr>
              </thead>
              <tbody>
                {shown.map((t) => (
                  <tr
                    key={t.id}
                    onClick={() => router.push("/tickets/" + t.id)}
                  >
                    <td>
                      <div className="flex items-center gap-3 min-w-0">
                        <span
                          className={
                            "avatar shade" + ((t.customer_id || 0) % 7)
                          }
                        >
                          {t.customer_name?.slice(0, 1) || "G"}
                        </span>
                        <div className="min-w-0">
                          <Link
                            href={"/tickets/" + t.id}
                            onClick={(e) => e.stopPropagation()}
                            className="subject"
                          >
                            {t.subject}
                          </Link>
                          <div className="subline">
                            #{t.id}
                            <i />
                            {t.customer_name || "Guest"}
                            <i />
                            <span className="capitalize">{t.channel}</span>
                          </div>
                          {t.category && (
                            <div className="compact-meta">
                              <span className="capitalize">{t.category}</span>
                              {t.priority && <span>{t.priority} priority</span>}
                              {t.confidence !== null && (
                                <span className="compact-score">
                                  {Math.round(t.confidence * 100)}% confidence
                                </span>
                              )}
                            </div>
                          )}
                        </div>
                      </div>
                    </td>
                    <td>
                      <Category value={t.category} />
                    </td>
                    <td>
                      <Priority value={t.priority} />
                    </td>
                    <td>
                      <Status value={t.status} />
                    </td>
                    <td>
                      <Confidence value={t.confidence} />
                    </td>
                    <td>
                      <Decision value={t.decision} />
                    </td>
                    <td>
                      <ChevronRight className="faint" />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!shown.length ? (
              <div className="empty">
                <Inbox />
                <h2>No matching tickets</h2>
                <button
                  className="btn"
                  onClick={() => {
                    setQuery("");
                    setStatus("all");
                    setCategory("");
                    setPage(0);
                  }}
                >
                  Clear filters
                </button>
              </div>
            ) : (
              <div className="pager">
                <span>
                  Showing {start + 1}–{start + shown.length} of{" "}
                  {filtered.length} tickets
                </span>
                <div className="flex items-center gap-2">
                  <button
                    className="btn square"
                    aria-label="Previous page"
                    disabled={!start}
                    onClick={() => setPage(start / pageSize - 1)}
                  >
                    <ChevronLeft />
                  </button>
                  <span>
                    {start / pageSize + 1} /{" "}
                    {Math.ceil(filtered.length / pageSize)}
                  </span>
                  <button
                    className="btn square"
                    aria-label="Next page"
                    disabled={start + pageSize >= filtered.length}
                    onClick={() => setPage(start / pageSize + 1)}
                  >
                    <ChevronRight />
                  </button>
                </div>
              </div>
            )}
          </section>
        </>
      )}
      {create && <NewTicket close={() => setCreate(false)} />}
    </>
  );
}
