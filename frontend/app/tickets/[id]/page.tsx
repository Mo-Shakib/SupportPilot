"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ArrowLeft,
  History,
  MessageSquare,
  Package,
  UserRound,
} from "lucide-react";
import DraftReview from "@/components/DraftReview";
import {
  Category,
  Channel,
  ErrorPanel,
  Loading,
  Priority,
  Status,
  useData,
} from "@/components/Common";
import type { Detail } from "@/lib/api";

const timestamp = (value: string) =>
  new Date(value).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });

export default function TicketDetail() {
  const { id } = useParams<{ id: string }>();
  const { data: t, error, refresh } = useData<Detail>("tickets/" + id);
  const customer = t?.customer?.name || "Guest";
  return (
    <>
      <Link className="back" href="/">
        <ArrowLeft />
        Ticket queue
      </Link>
      {error ? (
        <ErrorPanel message={error} retry={refresh} />
      ) : !t ? (
        <Loading />
      ) : (
        <>
          <div className="flex items-center gap-3 mb-6 flex-wrap">
            <h1>
              <span className="muted">#{t.id}</span> {t.subject}
            </h1>
            <Status value={t.status} />
          </div>
          <div className="columns">
            <aside className="stack">
              <section className="panel">
                <h2>
                  <UserRound />
                  Customer
                </h2>
                <div className="flex items-center gap-3">
                  <span className={"avatar shade" + ((t.customer_id || 0) % 7)}>
                    {customer[0]}
                  </span>
                  <div className="font-semibold">
                    {customer}
                    <div className="muted text-xs capitalize font-normal">
                      {t.customer
                        ? t.customer.plan + " plan"
                        : "No account linked"}
                    </div>
                  </div>
                </div>
                <dl>
                  <dt>Channel</dt>
                  <dd>
                    <Channel value={t.channel} />
                  </dd>
                  <dt>Category</dt>
                  <dd>
                    <Category value={t.category} />
                  </dd>
                  <dt>Priority</dt>
                  <dd>
                    <Priority value={t.priority} />
                  </dd>
                  <dt>Sentiment</dt>
                  <dd className="capitalize">{t.sentiment || "—"}</dd>
                </dl>
              </section>
              <section className="panel">
                <h2>
                  <Package />
                  Orders
                </h2>
                {t.orders.length ? (
                  t.orders.map((o) => (
                    <div className="order" key={o.order_number}>
                      <div className="flex justify-between font-medium">
                        <span>{o.order_number}</span>
                        <span>${o.total}</span>
                      </div>
                      {o.items_json.map((i, index) => (
                        <p key={index}>
                          {i.quantity} × {i.name}
                        </p>
                      ))}
                      <span className="text-xs muted capitalize">
                        {o.status}
                      </span>
                    </div>
                  ))
                ) : (
                  <p className="muted">No orders on file.</p>
                )}
              </section>
            </aside>
            <div className="stack">
              <section className="panel conversation">
                <h2>
                  <MessageSquare />
                  Conversation
                </h2>
                {t.messages.map((m, i) => (
                  <article key={i}>
                    <div className="flex gap-2 items-center justify-between">
                      <strong>
                        {m.author_type === "customer"
                          ? customer
                          : m.author_type === "agent"
                            ? "SupportPilot AI"
                            : "Support team"}
                      </strong>
                      <small>{timestamp(m.created_at)}</small>
                    </div>
                    <p>{m.body}</p>
                  </article>
                ))}
              </section>
              <section className="panel">
                <h2>
                  <History />
                  Audit log
                </h2>
                {t.audit_log.length ? (
                  t.audit_log.map((a, i) => (
                    <div className="activity" key={i}>
                      <div>
                        <b>
                          {a.action === "approve"
                            ? "Reply approved"
                            : a.action === "edit"
                              ? "Draft edited"
                              : "Ticket escalated"}
                        </b>{" "}
                        by user #{a.user_id}
                        {a.reason && <p>{a.reason}</p>}
                      </div>
                      <small>{timestamp(a.created_at)}</small>
                    </div>
                  ))
                ) : (
                  <p className="muted">No review actions yet.</p>
                )}
              </section>
            </div>
            <DraftReview ticket={t} refresh={refresh} />
          </div>
        </>
      )}
    </>
  );
}
