"use client";

import { useQuery } from "@tanstack/react-query";
import { useCallback, useState, useSyncExternalStore } from "react";
import { ScanStation, type Unverified } from "@/components/scan-station";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/lib/api";
import type { ScanResult } from "@/lib/onsite";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const STORE = "eventora_scanner";
const CHANGED = "eventora:scanner";

type Paired = {
  token: string;
  id: string;
  name: string;
  event_name: string;
  access_point_name: string | null;
  counter_name: string | null;
};

const subscribe = (notify: () => void) => {
  window.addEventListener(CHANGED, notify);
  window.addEventListener("storage", notify);
  return () => {
    window.removeEventListener(CHANGED, notify);
    window.removeEventListener("storage", notify);
  };
};

function save(value: Paired | null) {
  if (value) localStorage.setItem(STORE, JSON.stringify(value));
  else localStorage.removeItem(STORE);
  window.dispatchEvent(new Event(CHANGED));
}

/** Scanner requests carry only the device token, never an admin cookie. */
async function device(path: string, token: string | null, body?: unknown): Promise<Response> {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body) headers["Content-Type"] = "application/json";
  const response = await fetch(`${API_URL}/api/v1/scanner/${path}`, {
    method: body ? "POST" : "GET",
    headers,
    body: body ? JSON.stringify(body) : undefined,
    credentials: "omit",
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new ApiError(response.status, data.code ?? "error", data.message ?? "Request failed");
  }
  return response;
}

function PairForm() {
  const [error, setError] = useState<string | null>(null);
  return (
    <form
      className="space-y-4 rounded-3xl border bg-card p-6 shadow-sm"
      onSubmit={async (event) => {
        event.preventDefault();
        setError(null);
        const code = String(new FormData(event.currentTarget).get("code"));
        try {
          save(await (await device("pair", null, { code })).json());
        } catch (failure) {
          setError(failure instanceof ApiError ? failure.message : "No connection to the server");
        }
      }}
    >
      <div className="space-y-2">
        <Label htmlFor="pairing">Pairing code</Label>
        <Input id="pairing" name="code" required minLength={6} autoComplete="off" autoCapitalize="characters" />
        <p className="text-sm text-muted-foreground">
          Ask the event team to add this device under Scanners. A code works once, for ten minutes.
        </p>
      </div>
      {error ? <p className="text-sm text-destructive">{error}</p> : null}
      <Button type="submit">Pair this device</Button>
    </form>
  );
}

function Station({ paired }: { paired: Paired }) {
  const { token } = paired;
  const me = useQuery({
    queryKey: ["scanner-me", paired.id, token],
    queryFn: async () => (await device("me", token)).json(),
    refetchInterval: 30_000,
    retry: false,
  });
  const revoked = me.error instanceof ApiError && me.error.status === 401;
  const send = useCallback(
    async (code: string, key: string) =>
      (await device("scan", token, { code, idempotency_key: key })).json() as Promise<ScanResult>,
    [token],
  );
  const report = async (items: Unverified[]) => (await device("unverified", token, { items })).json();
  const loadPhoto = useCallback(
    async (attendeeId: string) => (await device(`attendees/${attendeeId}/photo`, token)).blob(),
    [token],
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="font-medium">{paired.event_name}</p>
          <p className="text-sm text-muted-foreground">
            {[paired.name, paired.access_point_name ?? "Main entrance check-in", paired.counter_name]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>
        <Button variant="ghost" onClick={() => save(null)}>
          Unpair
        </Button>
      </div>
      {revoked ? (
        <div className="space-y-2 rounded-3xl border-4 border-destructive bg-card p-6">
          <p className="font-heading text-2xl text-destructive">This scanner is no longer paired</p>
          <p>Unpair it here and enter a new code.</p>
        </div>
      ) : (
        <ScanStation scope={`device:${paired.id}`} send={send} report={report} loadPhoto={loadPhoto} />
      )}
    </div>
  );
}

export default function ScannerPage() {
  const raw = useSyncExternalStore(
    subscribe,
    () => localStorage.getItem(STORE) ?? "",
    () => "",
  );
  const paired: Paired | null = raw ? JSON.parse(raw) : null;
  return (
    <main className="mx-auto min-h-screen max-w-2xl space-y-6 p-4 md:p-8">
      <div>
        <p className="text-xs uppercase tracking-[0.28em] text-muted-foreground">Eventora</p>
        <h1 className="mt-2 font-heading text-4xl">Scanner</h1>
      </div>
      {paired ? <Station paired={paired} /> : <PairForm />}
    </main>
  );
}
