"use client";

import { useState, type FormEvent } from "react";
import { BookOpen, LoaderCircle, Plus, Search } from "lucide-react";
import { api, categories, type Article } from "@/lib/api";
import { useUser } from "@/components/Shell";
import { Category, Modal } from "@/components/Common";

export default function Knowledge() {
  const user = useUser();
  const [q, setQ] = useState(""),
    [results, setResults] = useState<Article[]>(),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [open, setOpen] = useState(false);
  async function search(e: FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      setResults(
        await api<Article[]>("kb/search?q=" + encodeURIComponent(q.trim())),
      );
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function publish(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const article = await api<Article>(
        "kb/articles",
        Object.fromEntries(new FormData(e.currentTarget)),
      );
      setQ("");
      setResults([article]);
      setOpen(false);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className="topline">
        <h1>Knowledge base</h1>
        {user.role !== "viewer" && (
          <button
            disabled={busy}
            className="btn primary"
            onClick={() => {
              setOpen(true);
              setError("");
            }}
          >
            <Plus />
            New article
          </button>
        )}
      </div>
      <section className="panel kb stack">
        <form className="flex gap-2" onSubmit={search}>
          <div className="search grow">
            <Search />
            <input
              aria-label="Search articles"
              type="search"
              maxLength={500}
              required
              placeholder="Search help articles…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
          <button className="btn" disabled={!q.trim() || busy}>
            {busy && !open ? (
              <LoaderCircle className="animate-spin" />
            ) : (
              "Search"
            )}
          </button>
        </form>
        {error && !open && <p role="alert">{error}</p>}
        {!results || !results.length ? (
          <div className="empty">
            <BookOpen />
            <h2>{results ? "No articles found" : "Find a help article"}</h2>
            <p>Try “password reset” or “where is my order”.</p>
          </div>
        ) : (
          results.map((a) => (
            <article key={a.id}>
              <Category value={a.category} />
              <h2 className="my-3">{a.title}</h2>
              <p>{a.body}</p>
            </article>
          ))
        )}
      </section>
      {open && (
        <Modal
          title="New article"
          close={() => {
            if (!busy) {
              setOpen(false);
              setError("");
            }
          }}
        >
          <form className="stack" onSubmit={publish}>
            <label>
              Title
              <input name="title" maxLength={200} required />
            </label>
            <label>
              Category
              <select name="category">
                {categories.map((c) => (
                  <option value={c} key={c}>
                    {c[0].toUpperCase() + c.slice(1)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Article body
              <textarea name="body" rows={7} maxLength={5000} required />
            </label>
            {error && <p role="alert">{error}</p>}
            <button className="btn primary" disabled={busy}>
              {busy ? "Publishing…" : "Publish article"}
            </button>
          </form>
        </Modal>
      )}
    </>
  );
}
