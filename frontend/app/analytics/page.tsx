"use client";

import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  ResponsiveContainer,
} from "recharts";
import {
  BadgeDollarSign,
  ChartColumn,
  Clock3,
  Sparkles,
  RefreshCw,
} from "lucide-react";
import { Loading, ErrorPanel, useData } from "@/components/Common";
import type { Stats } from "@/lib/api";
export default function Analytics() {
  const stats = useData<Stats>("analytics/summary");
  const breakdown = useData<{ category: string; count: number }[]>(
    "analytics/by-category",
  );
  const s = stats.data,
    data = breakdown.data;
  function refresh() {
    stats.refresh();
    breakdown.refresh();
  }
  const error = stats.error || breakdown.error;
  const money = (v: number) =>
    v.toLocaleString("en-US", {
      style: "currency",
      currency: "USD",
      maximumFractionDigits: 6,
    });
  return (
    <>
      <div className="topline">
        <h1>Analytics</h1>
        <button className="btn" onClick={refresh}>
          <RefreshCw />
          Refresh
        </button>
      </div>
      {error ? (
        <ErrorPanel message={error} retry={refresh} />
      ) : !s || !data ? (
        <Loading />
      ) : (
        <>
          <div className="metrics">
            <section className="panel">
              <h2>
                <Sparkles />
                Auto-resolution rate
              </h2>
              <strong>
                {s.auto_resolve_rate === null
                  ? "—"
                  : (s.auto_resolve_rate * 100).toLocaleString(undefined, {
                      maximumFractionDigits: 1,
                    }) + "%"}
              </strong>
              <p>
                {s.auto_resolved} of {s.processed_tickets} processed tickets
              </p>
            </section>
            <section className="panel">
              <h2>
                <Clock3 />
                Avg. response time
              </h2>
              <strong>
                {s.avg_response_ms === null
                  ? "—"
                  : (s.avg_response_ms / 1000).toFixed(2) + " s"}
              </strong>
              <p>Per completed agent run</p>
            </section>
            <section className="panel">
              <h2>
                <BadgeDollarSign />
                Cost per ticket
              </h2>
              <strong>
                {s.cost_per_ticket_usd === null
                  ? "—"
                  : money(s.cost_per_ticket_usd)}
              </strong>
              <p>{money(s.total_cost_usd)} across all processed tickets</p>
            </section>
          </div>
          <section className="panel chart">
            <h2>
              <ChartColumn />
              Tickets by category
            </h2>
            <p className="muted">
              {s.total_tickets} tickets across all statuses
            </p>
            {!data.length ? (
              <div className="empty">No tickets yet.</div>
            ) : (
              <div
                className="mt-7"
                style={{ height: Math.max(224, data.length * 52) }}
              >
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={data}
                    layout="vertical"
                    margin={{ right: 28, top: 5 }}
                  >
                    <CartesianGrid
                      horizontal={false}
                      strokeDasharray="4 4"
                      stroke="#e0e3e6"
                    />
                    <XAxis
                      type="number"
                      allowDecimals={false}
                      axisLine={false}
                      tickLine={false}
                      fontSize={12}
                    />
                    <YAxis
                      type="category"
                      dataKey="category"
                      tickFormatter={(v) => v[0].toUpperCase() + v.slice(1)}
                      width={104}
                      tickMargin={10}
                      axisLine={false}
                      tickLine={false}
                      fontSize={13}
                    />
                    <Tooltip cursor={{ fill: "#faf7f5" }} />
                    <Bar
                      name="Tickets"
                      dataKey="count"
                      fill="#ed6038"
                      radius={[0, 5, 5, 0]}
                      maxBarSize={28}
                      label={{
                        position: "right",
                        fontSize: 13,
                        fill: "#404249",
                      }}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </section>
        </>
      )}
    </>
  );
}
