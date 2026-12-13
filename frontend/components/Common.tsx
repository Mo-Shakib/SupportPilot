"use client";

import { useRef, useEffect, useState, type ReactNode } from "react";
import {
  X,
  LoaderCircle,
  Box,
  Truck,
  UserRound,
  CreditCard,
  ShoppingBag,
  Wrench,
  CheckCheck,
  UserRoundCheck,
  ArrowUpRight,
  Clock3,
  Mail,
  MessagesSquare,
  Globe2,
} from "lucide-react";
import { api } from "@/lib/api";

export const statuses: Record<string, string> = {
  new: "New",
  waiting_human: "In review",
  resolved: "Resolved",
  escalated: "Escalated",
  triaged: "Triaged",
};
export function Status({ value }: { value: string }) {
  return (
    <span className={"badge " + value}>
      <i />
      {statuses[value] || value}
    </span>
  );
}
export function Category({ value }: { value: string | null }) {
  if (!value) return <span className="faint">Unclassified</span>;
  const icons = {
    product: Box,
    shipping: Truck,
    account: UserRound,
    billing: CreditCard,
    orders: ShoppingBag,
    technical: Wrench,
  };
  const Icon = icons[value as keyof typeof icons] || Box;
  return (
    <span className="inline-flex items-center gap-2 capitalize">
      <Icon className="muted" />
      {value}
    </span>
  );
}
export function Channel({ value }: { value: string }) {
  const Icon =
    value === "chat" ? MessagesSquare : value === "email" ? Mail : Globe2;
  return (
    <span className="inline-flex items-center gap-1.5 capitalize">
      <Icon />
      {value}
    </span>
  );
}
export function Decision({ value }: { value: string | null }) {
  const Icon =
    value === "auto_resolve"
      ? CheckCheck
      : value === "needs_review"
        ? UserRoundCheck
        : value === "escalate"
          ? ArrowUpRight
          : Clock3;
  return (
    <span className={"decision " + (value || "pending")}>
      <Icon />
      {value === "auto_resolve"
        ? "Auto-resolve"
        : value === "needs_review"
          ? "Needs review"
          : value === "escalate"
            ? "Escalate"
            : "Pending"}
    </span>
  );
}
export function Priority({ value }: { value: string | null }) {
  return value ? (
    <span className={"priority " + value}>
      <i>
        <b />
        <b />
        <b />
      </i>
      {value}
    </span>
  ) : (
    <span className="faint">—</span>
  );
}
export function Confidence({ value }: { value: number | null }) {
  return value === null ? (
    <span className="faint">—</span>
  ) : (
    <span className="confidence">
      <i>
        <b
          style={{
            width: Math.round(value * 100) + "%",
            background:
              value >= 0.85 ? "#289879" : value >= 0.6 ? "#eea235" : "#d25d39",
          }}
        />
      </i>
      {Math.round(value * 100)}%
    </span>
  );
}
export function Modal({
  title,
  children,
  close,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = ref.current!;
    node.showModal();
    return () => node.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="p-6">
        <div className="flex items-center justify-between mb-5">
          <h2>{title}</h2>
          <button
            type="button"
            className="icon"
            aria-label="Close"
            onClick={close}
          >
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
export function Loading() {
  return (
    <div className="empty">
      <LoaderCircle className="animate-spin" />
      Loading…
    </div>
  );
}
export function ErrorPanel({
  message,
  retry,
}: {
  message: string;
  retry: () => void;
}) {
  return (
    <div className="empty">
      <p role="alert">{message}</p>
      <button className="btn" onClick={retry}>
        Try again
      </button>
    </div>
  );
}
export function useData<T>(path: string) {
  const [data, setData] = useState<T>(),
    [error, setError] = useState(""),
    [version, tick] = useState(0);
  useEffect(() => {
    let active = true;
    setError("");
    setData(undefined);
    api<T>(path)
      .then((d) => {
        if (active) setData(d);
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [path, version]);
  return { data, error, refresh: () => tick((v) => v + 1) };
}
