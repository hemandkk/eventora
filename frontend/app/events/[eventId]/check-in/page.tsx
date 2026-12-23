"use client";

import { useParams } from "next/navigation";
import { useCallback, useRef, useState, useSyncExternalStore } from "react";
import { AttendeePhoto } from "@/components/attendee-photo";
import { QrCamera } from "@/components/qr-camera";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError } from "@/lib/api";
import { clock, RESULT_LABELS, type ScanResult } from "@/lib/onsite";

const STATION_KEY = "eventora_station";
const subscribe = (notify: () => void) => {
  window.addEventListener("storage", notify);
  return () => window.removeEventListener("storage", notify);
};

export default function CheckInPage() {
  const params = useParams<{ eventId: string }>();
  const saved = useSyncExternalStore(
    subscribe,
    () => localStorage.getItem(STATION_KEY),
    () => null,
  );
  const [typed, setTyped] = useState<string | null>(null);
  const station = typed ?? saved ?? "Main entrance";
  const [code, setCode] = useState("");
  const [camera, setCamera] = useState(false);
  const [result, setResult] = useState<ScanResult | null>(null);
  const [failure, setFailure] = useState<{ message: string; code: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);
  // Keeping the key until the server answers makes a retry safe after a dropped connection.
  const pending = useRef<{ code: string; key: string } | null>(null);

  const submit = useCallback(
    async (value: string) => {
      const scanned = value.trim();
      if (!scanned || inFlight.current) return;
      inFlight.current = true;
      setBusy(true);
      setResult(null);
      setFailure(null);
      if (pending.current?.code !== scanned) {
        pending.current = { code: scanned, key: crypto.randomUUID() };
      }
      try {
        const response = await api<ScanResult>(`/api/v1/events/${params.eventId}/check-ins/scan`, {
          method: "POST",
          body: JSON.stringify({
            code: scanned,
            station: station.trim() || "Main entrance",
            idempotency_key: pending.current.key,
          }),
        });
        pending.current = null;
        setResult(response);
        setCode("");
      } catch (error) {
        setFailure({
          code: scanned,
          message: error instanceof ApiError ? error.message : "No connection to the server",
        });
      } finally {
        inFlight.current = false;
        setBusy(false);
      }
    },
    [params.eventId, station],
  );

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">At the door</p>
        <h1 className="mt-2 font-heading text-4xl">Check-in</h1>
      </div>

      <div aria-live="assertive">
        {failure ? (
          <section className="space-y-2 rounded-3xl border-4 border-destructive bg-card p-6">
            <h2 className="font-heading text-3xl text-destructive">Not checked in</h2>
            <p>{failure.message}. Do not admit on this attempt.</p>
            <Button onClick={() => submit(failure.code)}>Retry</Button>
          </section>
        ) : result ? (
          <section
            className={`flex gap-4 rounded-3xl p-6 text-white ${result.result === "granted" ? "bg-emerald-700" : "bg-red-700"}`}
          >
            {result.has_photo && result.attendee_id ? (
              <AttendeePhoto
                eventId={params.eventId}
                attendeeId={result.attendee_id}
                className="size-28 rounded-2xl object-cover"
              />
            ) : null}
            <div>
              <h2 className="font-heading text-3xl">{RESULT_LABELS[result.result]}</h2>
              {result.attendee_name ? <p className="text-xl">{result.attendee_name}</p> : null}
              <p className="text-sm">
                {[result.company, result.package_name, result.ticket_code].filter(Boolean).join(" · ")}
              </p>
              {result.denial_reason ? (
                <p className="mt-1">
                  {result.denial_reason}
                  {result.result === "already_used" && result.checked_in_at ? ` at ${clock(result.checked_in_at)}` : ""}
                </p>
              ) : null}
            </div>
          </section>
        ) : (
          <p className="rounded-3xl border bg-card p-6 text-muted-foreground">
            {busy ? "Checking..." : "Ready to scan."}
          </p>
        )}
      </div>

      <form
        className="space-y-4 rounded-3xl border bg-card p-6 shadow-sm"
        onSubmit={(event) => {
          event.preventDefault();
          submit(code);
        }}
      >
        <div className="space-y-2">
          <Label htmlFor="station">Gate or counter name</Label>
          <Input
            id="station"
            value={station}
            maxLength={80}
            onChange={(event) => {
              setTyped(event.target.value);
              localStorage.setItem(STATION_KEY, event.target.value);
            }}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="code">Ticket code or handheld scanner input</Label>
          <Input
            id="code"
            autoFocus
            autoComplete="off"
            value={code}
            onChange={(event) => setCode(event.target.value)}
            placeholder="TKT-XXXXXXXX"
          />
        </div>
        <div className="flex gap-2">
          <Button type="submit" disabled={busy}>
            Check in
          </Button>
          <Button type="button" variant="outline" onClick={() => setCamera((on) => !on)}>
            {camera ? "Stop camera" : "Use camera"}
          </Button>
        </div>
        {camera ? <QrCamera onCode={submit} /> : null}
      </form>
    </div>
  );
}
