"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { AccessLive } from "@/components/access-live";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { clock, loadError, RESULT_LABELS, type ScanResult } from "@/lib/onsite";
import { METHOD_LABELS } from "@/lib/payments";

type Dashboard = {
  expected: number;
  checked_in: number;
  remaining: number;
  walk_ins: number;
  denied: number;
  packages: { name: string; expected: number; checked_in: number }[];
  stations: { station: string; checked_in: number }[];
  recent: ScanResult[];
  collections: { staff: string; method: string; currency: string; amount: string; count: number }[] | null;
};

export default function LiveDashboardPage() {
  const params = useParams<{ eventId: string }>();
  const query = useQuery({
    queryKey: ["check-in-dashboard", params.eventId],
    queryFn: () => api<Dashboard>(`/api/v1/events/${params.eventId}/check-ins/dashboard`),
    refetchInterval: 5000,
  });

  if (query.isLoading) return <p>Loading dashboard...</p>;
  if (!query.data) return <p className="text-destructive">{loadError(query.error, "check-in reports")}</p>;
  const data = query.data;
  const stats: [string, number][] = [
    ["Checked in", data.checked_in],
    ["Still to arrive", data.remaining],
    ["Expected", data.expected],
    ["Walk-ins", data.walk_ins],
    ["Denied scans", data.denied],
  ];

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Venue</p>
        <h1 className="mt-2 font-heading text-4xl">Live dashboard</h1>
        <p className="mt-2 text-muted-foreground">
          Updates every 5 seconds{query.isError ? " · connection lost, showing the last figures" : ""}.
        </p>
      </div>
      <div className="grid gap-4 md:grid-cols-3 xl:grid-cols-5">
        {stats.map(([label, value]) => (
          <Card key={label}>
            <CardHeader>
              <CardTitle>{label}</CardTitle>
            </CardHeader>
            <CardContent className="font-heading text-4xl">{value}</CardContent>
          </Card>
        ))}
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <section className="space-y-2 rounded-3xl border bg-card p-6 shadow-sm">
          <h2 className="font-heading text-2xl">By package</h2>
          {data.packages.map((item) => (
            <div key={item.name} className="text-sm">
              <p className="flex justify-between">
                <span>{item.name}</span>
                <span>
                  {item.checked_in} / {item.expected}
                </span>
              </p>
              <progress className="h-2 w-full" value={item.checked_in} max={item.expected || 1} />
            </div>
          ))}
        </section>
        <section className="space-y-2 rounded-3xl border bg-card p-6 shadow-sm">
          <h2 className="font-heading text-2xl">By gate</h2>
          {data.stations.length === 0 ? <p className="text-sm text-muted-foreground">No check-ins yet.</p> : null}
          {data.stations.map((item) => (
            <p key={item.station} className="flex justify-between text-sm">
              <span>{item.station}</span>
              <span>{item.checked_in}</span>
            </p>
          ))}
          {data.collections?.length ? (
            <>
              <h2 className="pt-4 font-heading text-2xl">Collected at the venue</h2>
              {data.collections.map((item) => (
                <p key={`${item.staff}-${item.method}-${item.currency}`} className="flex justify-between text-sm">
                  <span>
                    {item.staff} · {item.method === "cash" ? "Cash" : METHOD_LABELS[item.method]} × {item.count}
                  </span>
                  <span>
                    {item.currency} {item.amount}
                  </span>
                </p>
              ))}
            </>
          ) : null}
        </section>
      </div>
      <section className="space-y-2 rounded-3xl border bg-card p-6 shadow-sm">
        <h2 className="font-heading text-2xl">Recent scans</h2>
        {data.recent.map((scan) => (
          <div key={scan.id} className="flex flex-wrap items-center justify-between gap-2 border-b py-2 text-sm last:border-0">
            <span>
              {clock(scan.scanned_at)} · {scan.attendee_name ?? "Unknown code"} · {scan.station}
            </span>
            <Badge variant={scan.result === "granted" ? "default" : "destructive"}>{RESULT_LABELS[scan.result]}</Badge>
          </div>
        ))}
      </section>
      <AccessLive eventId={params.eventId} />
    </div>
  );
}
