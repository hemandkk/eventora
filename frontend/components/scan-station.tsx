"use client";

import { useCallback, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { toast } from "sonner";
import { AttendeePhoto } from "@/components/attendee-photo";
import { QrCamera } from "@/components/qr-camera";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/lib/api";
import { clock, RESULT_LABELS, type ScanResult } from "@/lib/onsite";

export type Unverified = { code: string; idempotency_key: string; captured_at: string };

const CHANGED = "eventora:unverified";

function subscribe(notify: () => void) {
  window.addEventListener(CHANGED, notify);
  window.addEventListener("storage", notify);
  return () => {
    window.removeEventListener(CHANGED, notify);
    window.removeEventListener("storage", notify);
  };
}

function readQueue(key: string): Unverified[] {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "[]");
  } catch {
    return [];
  }
}

function writeQueue(key: string, items: Unverified[]) {
  localStorage.setItem(key, JSON.stringify(items));
  window.dispatchEvent(new Event(CHANGED));
}

/**
 * The scanning screen. It never grants anything on its own: without an answer from the
 * server it says so, keeps the scan, and can later report it as "not verified".
 */
export function ScanStation({
  scope,
  send,
  report,
  loadPhoto,
}: {
  /** Separates the offline queue of one gate or counter from another. */
  scope: string;
  send: (code: string, key: string) => Promise<ScanResult>;
  report: (items: Unverified[]) => Promise<{ results: { idempotency_key: string; result: string }[] }>;
  loadPhoto: (attendeeId: string) => Promise<Blob>;
}) {
  const storageKey = `eventora_unverified:${scope}`;
  const raw = useSyncExternalStore(
    subscribe,
    () => localStorage.getItem(storageKey) ?? "[]",
    () => "[]",
  );
  const queued = useMemo<Unverified[]>(() => {
    try {
      return JSON.parse(raw);
    } catch {
      return [];
    }
  }, [raw]);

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
      const { key } = pending.current;
      const without = () => readQueue(storageKey).filter((item) => item.idempotency_key !== key);
      try {
        const response = await send(scanned, key);
        pending.current = null;
        writeQueue(storageKey, without());
        setResult(response);
        setCode("");
      } catch (error) {
        const unreachable = !(error instanceof ApiError) || error.status >= 500;
        if (unreachable) {
          writeQueue(storageKey, [
            ...without(),
            { code: scanned, idempotency_key: key, captured_at: new Date().toISOString() },
          ]);
          setCode("");
        }
        setFailure({
          code: scanned,
          message: error instanceof ApiError && !unreachable ? error.message : "No connection to the server",
        });
      } finally {
        inFlight.current = false;
        setBusy(false);
      }
    },
    [send, storageKey],
  );

  async function sendQueue() {
    const batch = readQueue(storageKey).slice(0, 200);
    try {
      const { results } = await report(batch);
      const done = new Set(results.map((item) => item.idempotency_key));
      writeQueue(storageKey, readQueue(storageKey).filter((item) => !done.has(item.idempotency_key)));
      // A logged key is spent: scanning that code again must be a new, live attempt.
      if (pending.current && done.has(pending.current.key)) pending.current = null;
      const granted = results.filter((item) => item.result === "granted").length;
      toast.success(
        `Logged ${results.length} scan(s).` +
          (granted ? ` ${granted} had already been granted before the connection dropped.` : ""),
      );
      setFailure(null);
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Still no connection");
    }
  }

  return (
    <div className="space-y-6">
      <div aria-live="assertive">
        {failure ? (
          <section className="space-y-2 rounded-3xl border-4 border-destructive bg-card p-6">
            <h2 className="font-heading text-3xl text-destructive">Not verified</h2>
            <p>{failure.message}. Do not admit on this attempt.</p>
            <Button onClick={() => submit(failure.code)}>Retry</Button>
          </section>
        ) : result ? (
          <section
            className={`flex gap-4 rounded-3xl p-6 text-white ${result.result === "granted" ? "bg-emerald-700" : "bg-red-700"}`}
          >
            {result.has_photo && result.attendee_id ? (
              <AttendeePhoto
                load={loadPhoto}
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
                  {result.result === "already_used" && result.checked_in_at && !result.access_point_name
                    ? ` at ${clock(result.checked_in_at)}`
                    : ""}
                </p>
              ) : null}
              {result.result === "granted" && result.remaining_uses ? (
                <p className="mt-1">{result.remaining_uses} more use(s) left</p>
              ) : null}
            </div>
          </section>
        ) : (
          <p className="rounded-3xl border bg-card p-6 text-muted-foreground">
            {busy ? "Checking..." : "Ready to scan."}
          </p>
        )}
      </div>

      {queued.length ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-destructive p-4 text-sm">
          <span>
            {queued.length} scan(s) were never verified. Logging them records the attempt and admits no one.
          </span>
          <Button variant="outline" onClick={sendQueue}>
            Send to log
          </Button>
        </div>
      ) : null}

      <form
        className="space-y-4 rounded-3xl border bg-card p-6 shadow-sm"
        onSubmit={(event) => {
          event.preventDefault();
          submit(code);
        }}
      >
        <div className="space-y-2">
          <Label htmlFor="code">Ticket code, card tap, or handheld scanner input</Label>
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
            Check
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
