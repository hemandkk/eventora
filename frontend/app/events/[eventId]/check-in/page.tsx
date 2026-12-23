"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useCallback, useState, useSyncExternalStore } from "react";
import { ScanStation, type Unverified } from "@/components/scan-station";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { selectClass, type AccessPointList } from "@/lib/access";
import { api, apiBlob } from "@/lib/api";
import type { ScanResult } from "@/lib/onsite";

const STATION_KEY = "eventora_station";
const PLACE_KEY = "eventora_scan_place";
const subscribe = (notify: () => void) => {
  window.addEventListener("storage", notify);
  return () => window.removeEventListener("storage", notify);
};

/** A per-browser setting that survives reloads. */
function useStored(key: string): [string | null, (value: string) => void] {
  const saved = useSyncExternalStore(
    subscribe,
    () => localStorage.getItem(key),
    () => null,
  );
  const [typed, setTyped] = useState<string | null>(null);
  const set = (value: string) => {
    setTyped(value);
    localStorage.setItem(key, value);
  };
  return [typed ?? saved, set];
}

export default function CheckInPage() {
  const params = useParams<{ eventId: string }>();
  const base = `/api/v1/events/${params.eventId}`;
  const [savedStation, setStation] = useStored(STATION_KEY);
  const station = savedStation ?? "Main entrance";
  // Stored as "eventId|pointId|counterId" so another event never inherits the choice.
  const [place, setPlace] = useStored(PLACE_KEY);
  const [placeEvent, pointId = "", counterId = ""] = (place ?? "").split("|");
  const points = useQuery({
    queryKey: ["access-points", params.eventId],
    queryFn: () => api<AccessPointList>(`${base}/access-points`),
  });
  const point =
    placeEvent === params.eventId ? points.data?.access_points.find((item) => item.id === pointId) : undefined;
  const counters = point?.counters.filter((item) => item.status === "active") ?? [];
  const counter = counters.find((item) => item.id === counterId);
  const stationName = station.trim() || "Main entrance";
  // Plain strings, so memoized callbacks do not depend on query objects.
  const activePoint = String(point?.id ?? "");
  const activeCounter = String(counter?.id ?? "");

  const send = useCallback(
    (code: string, key: string) =>
      api<ScanResult>(activePoint ? `${base}/access-points/${activePoint}/scan` : `${base}/check-ins/scan`, {
        method: "POST",
        body: JSON.stringify(
          activePoint
            ? { code, idempotency_key: key, counter_id: activeCounter || null }
            : { code, idempotency_key: key, station: stationName },
        ),
      }),
    [base, activePoint, activeCounter, stationName],
  );
  const report = (items: Unverified[]) =>
    api<{ results: { idempotency_key: string; result: string }[] }>(`${base}/access-scans/unverified`, {
      method: "POST",
      body: JSON.stringify({ items, access_point_id: activePoint || null, counter_id: activeCounter || null, station: stationName }),
    });
  const loadPhoto = useCallback(
    (attendeeId: string) => apiBlob(`${base}/onsite/attendees/${attendeeId}/photo`),
    [base],
  );
  const scope = `${params.eventId}:${activePoint || "entrance"}:${activeCounter}`;

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">At the door</p>
        <h1 className="mt-2 font-heading text-4xl">Check-in</h1>
      </div>

      <div className="grid gap-4 rounded-3xl border bg-card p-6 shadow-sm md:grid-cols-2">
        <label className="space-y-2 text-sm">
          Scanning at
          <select
            id="place"
            className={selectClass}
            value={point?.id ?? ""}
            onChange={(event) => setPlace(`${params.eventId}|${event.target.value}|`)}
          >
            <option value="">Main entrance check-in</option>
            {points.data?.access_points.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        {!point ? (
          <div className="space-y-2">
            <Label htmlFor="station">Gate or counter name</Label>
            <Input id="station" value={station} maxLength={80} onChange={(event) => setStation(event.target.value)} />
          </div>
        ) : counters.length ? (
          <label className="space-y-2 text-sm">
            Counter
            <select
              id="counter"
              className={selectClass}
              value={counter?.id ?? ""}
              onChange={(event) => setPlace(`${params.eventId}|${point.id}|${event.target.value}`)}
            >
              <option value="">No specific counter</option>
              {counters.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
        ) : null}
      </div>

      <ScanStation key={scope} scope={scope} send={send} report={report} loadPhoto={loadPhoto} />
    </div>
  );
}
