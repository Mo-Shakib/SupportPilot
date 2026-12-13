export type Profile = {
  email: string;
  role: "admin" | "agent" | "viewer";
  tenant: string;
};
export type Customer = { id: number; name: string; plan: string };
export type Ticket = {
  id: number;
  customer_id: number | null;
  subject: string;
  customer_name: string | null;
  channel: string;
  category: string | null;
  priority: string | null;
  status: string;
  confidence: number | null;
  decision: string | null;
  sentiment: string | null;
};
export type Article = {
  id: number;
  category: string;
  title: string;
  body: string;
};
export type Detail = Ticket & {
  customer: Customer | null;
  orders: {
    order_number: string;
    status: string;
    total: string;
    items_json: { name: string; quantity: number }[];
  }[];
  body: string;
  messages: { author_type: string; body: string; created_at: string }[];
  audit_log: {
    action: string;
    reason: string | null;
    user_id: number;
    created_at: string;
  }[];
  kb_citations: Article[];
  draft_reply: string | null;
  reasoning: string | null;
  tool_results: { tool: string; output: Record<string, unknown> }[];
};
export type Stats = {
  total_tickets: number;
  processed_tickets: number;
  auto_resolved: number;
  auto_resolve_rate: number | null;
  avg_response_ms: number | null;
  cost_per_ticket_usd: number | null;
  total_cost_usd: number;
};
export const categories = [
  "shipping",
  "billing",
  "account",
  "orders",
  "product",
  "technical",
];

export async function api<T>(path: string, data?: unknown): Promise<T> {
  const res = await fetch("/api/" + path, {
    cache: "no-store",
    ...(data === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        }),
  });
  if (res.status === 401 && path !== "login")
    window.dispatchEvent(new Event("signed-out"));
  const result = await res.json();
  if (!res.ok) {
    const reason = Array.isArray(result.detail)
      ? result.detail[0]?.msg
      : result.detail;
    throw new Error(reason || "Request failed. Try again.");
  }
  return result;
}

export async function tickets() {
  const rows: Ticket[] = [];
  while (true) {
    const batch = await api<Ticket[]>(
      "tickets?limit=100&offset=" + rows.length,
    );
    rows.push(...batch);
    if (batch.length < 100) return rows;
  }
}
