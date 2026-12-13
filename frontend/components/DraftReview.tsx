"use client";

import { useState } from "react";
import {
  BookOpen,
  Check,
  ChevronDown,
  CornerUpRight,
  LoaderCircle,
  PencilLine,
  Sparkles,
} from "lucide-react";
import { api, type Detail } from "@/lib/api";
import { Confidence, Decision, Modal } from "./Common";
import { useUser } from "./Shell";

export default function DraftReview({
  ticket: t,
  refresh,
}: {
  ticket: Detail;
  refresh: () => void;
}) {
  const canReview = useUser().role !== "viewer";
  const [draft, setDraft] = useState(t.draft_reply || ""),
    [editing, setEditing] = useState(false);
  const [reason, setReason] = useState(""),
    [modal, setModal] = useState(false),
    [error, setError] = useState(""),
    [busy, setBusy] = useState("");
  async function act(action: string, payload = {}) {
    setBusy(action);
    setError("");
    try {
      await api("tickets/" + t.id + "/" + action, payload);
      setModal(false);
      setEditing(false);
      refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }
  const controls =
    canReview &&
    (t.status === "new" ||
      t.status === "waiting_human" ||
      t.status === "triaged");
  return (
    <section className="panel draft">
      <h2>
        <Sparkles className="accent" />
        AI draft
      </h2>
      {t.decision && (
        <div className="flex justify-between flex-wrap gap-2">
          <Decision value={t.decision} />
          <Confidence value={t.confidence} />
        </div>
      )}
      {t.reasoning && <p className="muted text-sm">{t.reasoning}</p>}
      {editing ? (
        <label>
          Reply
          <textarea
            autoFocus
            rows={10}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            maxLength={5000}
          />
        </label>
      ) : t.draft_reply ? (
        <div className="reply">{t.draft_reply}</div>
      ) : (
        <p className="muted">
          {t.status === "new"
            ? "Run the agent to classify the ticket and prepare a reply from the knowledge base."
            : "No draft available."}
        </p>
      )}
      {t.kb_citations.map((a) => (
        <details key={a.id}>
          <summary>
            <BookOpen />
            {a.title}
            <ChevronDown />
          </summary>
          <p>{a.body}</p>
        </details>
      ))}
      {error && !modal && <p role="alert">{error}</p>}
      {controls && (
        <fieldset disabled={!!busy} className="flex flex-wrap gap-2">
          {editing ? (
            <>
              <button
                className="btn primary"
                disabled={!draft.trim() || draft === t.draft_reply}
                onClick={() => act("edit", { draft_reply: draft })}
              >
                Save edit
              </button>
              <button
                className="btn"
                onClick={() => {
                  setDraft(t.draft_reply || "");
                  setEditing(false);
                  setError("");
                }}
              >
                Cancel
              </button>
            </>
          ) : (
            <>
              {t.status === "new" && (
                <button
                  className="btn primary grow"
                  onClick={() => act("run-agent")}
                >
                  {busy === "run-agent" ? (
                    <>
                      <LoaderCircle className="animate-spin" />
                      Running agent…
                    </>
                  ) : (
                    <>
                      <Sparkles />
                      Run agent
                    </>
                  )}
                </button>
              )}
              {t.status === "waiting_human" && t.draft_reply && (
                <>
                  <button
                    className="btn primary grow"
                    onClick={() => act("approve")}
                  >
                    <Check />
                    {busy === "approve" ? "Approving…" : "Approve"}
                  </button>
                  <button className="btn" onClick={() => setEditing(true)}>
                    <PencilLine />
                    Edit
                  </button>
                </>
              )}
              <button
                className="btn"
                onClick={() => {
                  setError("");
                  setModal(true);
                }}
              >
                <CornerUpRight />
                Escalate
              </button>
            </>
          )}
        </fieldset>
      )}
      {modal && (
        <Modal title="Escalate ticket" close={() => setModal(false)}>
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              act("escalate", { reason });
            }}
          >
            <label>
              Reason
              <textarea
                rows={4}
                value={reason}
                required
                maxLength={1000}
                onChange={(e) => setReason(e.target.value)}
              />
            </label>
            {error && <p role="alert">{error}</p>}
            <div className="actions">
              <button
                className="btn"
                type="button"
                onClick={() => setModal(false)}
              >
                Cancel
              </button>
              <button
                className="btn primary"
                disabled={!!busy || !reason.trim()}
              >
                Escalate ticket
              </button>
            </div>
          </form>
        </Modal>
      )}
    </section>
  );
}
