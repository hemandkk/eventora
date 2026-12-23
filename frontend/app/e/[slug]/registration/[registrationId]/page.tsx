"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { AttendeeExperience } from "@/components/attendee-experience";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { saveBlob } from "@/lib/api";
import { humanize, METHOD_LABELS, publicBlob, publicJson, type PublicRegistrationSummary } from "@/lib/payments";

type RazorpayOrder = { key_id: string; order_id: string; amount: number; currency: string; name: string };
type RazorpayWindow = Window & {
  Razorpay?: new (options: Record<string, unknown>) => { open: () => void };
};

function loadRazorpay(): Promise<void> {
  if ((window as RazorpayWindow).Razorpay) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.onload = () => resolve();
    script.onerror = () => {
      script.remove();
      reject(new Error("Unable to load the payment window"));
    };
    document.body.appendChild(script);
  });
}

export default function PublicRegistrationStatusPage() {
  const params = useParams<{ slug: string; registrationId: string }>();
  const [token, setToken] = useState<string | null>(null);
  const [data, setData] = useState<PublicRegistrationSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [method, setMethod] = useState("");
  const [reference, setReference] = useState("");
  const [receipt, setReceipt] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const id = params.registrationId;

  const load = useCallback(
    async (value: string) => {
      setData(await publicJson<PublicRegistrationSummary>(id, value));
    },
    [id],
  );

  useEffect(() => {
    // The private token lives in the URL fragment, which never reaches a server.
    const value = new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "";
    publicJson<PublicRegistrationSummary>(id, value)
      .then((summary) => {
        setToken(value);
        setData(summary);
      })
      .catch(() => setError("This registration link is invalid or has expired."));
  }, [id]);

  if (error) return <main className="mx-auto max-w-xl p-8 text-destructive">{error}</main>;
  if (!data || token === null) return <main className="p-8">Loading your registration...</main>;

  const checkout = data.checkout;
  const awaiting = data.payments.some((payment) => payment.status === "pending");
  const lastRejected = data.payments.at(-1)?.status === "failed" ? data.payments.at(-1) : null;
  const selected = checkout?.methods.includes(method) ? method : (checkout?.methods[0] ?? "");

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setNotice(null);
    try {
      await action();
    } catch (actionError) {
      setNotice(actionError instanceof Error ? actionError.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  async function pay() {
    const result = await publicJson<{ payment_id: string; razorpay: RazorpayOrder | null }>(id, token!, "/payments", {
      method: "POST",
      body: JSON.stringify({ method: selected, reference: reference || null }),
    });
    if (result.razorpay) {
      const order = result.razorpay;
      await loadRazorpay();
      const Razorpay = (window as RazorpayWindow).Razorpay!;
      new Razorpay({
        key: order.key_id,
        order_id: order.order_id,
        amount: order.amount,
        currency: order.currency,
        name: order.name,
        handler: (response: Record<string, string>) =>
          run(async () => {
            setData(
              await publicJson<PublicRegistrationSummary>(id, token!, "/payments/razorpay/verify", {
                method: "POST",
                body: JSON.stringify(response),
              }),
            );
          }),
      }).open();
      return;
    }
    if (receipt) {
      const form = new FormData();
      form.append("file", receipt);
      try {
        await publicJson(id, token!, `/payments/${result.payment_id}/receipt`, { method: "POST", body: form });
      } catch (uploadError) {
        setNotice(
          `Payment details sent, but the receipt was not uploaded: ${uploadError instanceof Error ? uploadError.message : ""}`,
        );
      }
    }
    setReference("");
    setReceipt(null);
    await load(token!);
  }

  const download = (path: string, name: string) => run(async () => saveBlob(await publicBlob(id, token, path), name));

  return (
    <main className="min-h-screen bg-muted/40 px-6 py-12 md:px-16">
      <div className="mx-auto max-w-2xl space-y-6">
        <a href={`/e/${data.event.slug}`} className="text-sm underline">
          Back to {data.event.title}
        </a>
        <div>
          <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">{data.registration_code}</p>
          <h1 className="mt-2 font-heading text-4xl">
            {data.status === "confirmed" ? "You are registered" : "Your registration"}
          </h1>
          <p className="mt-2 text-muted-foreground">
            {data.package_name} · {data.currency} {data.total_amount} · Status: {humanize(data.status)}
          </p>
          <p className="mt-1 text-sm text-muted-foreground">
            Bookmark this page to return to your payment status and tickets.
          </p>
        </div>

        {checkout ? (
          <section className="space-y-4 rounded-3xl border bg-card p-6 shadow-sm">
            <h2 className="font-heading text-2xl">Payment</h2>
            {lastRejected ? (
              <p className="text-sm text-destructive">
                Your last payment was not accepted: {lastRejected.rejection_reason}
              </p>
            ) : null}
            {awaiting ? (
              <p>Your payment is awaiting verification by the organizer.</p>
            ) : checkout.methods.length === 0 ? (
              <p>The organizer has not opened online payment yet. Please contact them to pay.</p>
            ) : (
              <form
                className="space-y-4"
                onSubmit={(formEvent) => {
                  formEvent.preventDefault();
                  run(pay);
                }}
              >
                <div className="space-y-2">
                  <Label htmlFor="method">Payment method</Label>
                  <select
                    id="method"
                    className="h-9 w-full rounded-lg border bg-background px-3 text-sm"
                    value={selected}
                    onChange={(changeEvent) => setMethod(changeEvent.target.value)}
                  >
                    {checkout.methods.map((item) => (
                      <option key={item} value={item}>
                        {METHOD_LABELS[item]}
                      </option>
                    ))}
                  </select>
                </div>
                {selected === "upi" && checkout.upi ? (
                  <div className="space-y-2 text-sm">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={checkout.upi.qr} alt="UPI payment QR code" className="size-44 rounded-xl border" />
                    <p>Pay to {checkout.upi.upi_id}</p>
                    <a className="underline" href={checkout.upi.uri}>
                      Open a UPI app
                    </a>
                  </div>
                ) : null}
                {selected === "bank_transfer" && checkout.bank ? (
                  <dl className="grid grid-cols-2 gap-1 text-sm">
                    {Object.entries(checkout.bank).map(([key, value]) => (
                      <div key={key} className="contents">
                        <dt className="capitalize text-muted-foreground">{humanize(key)}</dt>
                        <dd>{value}</dd>
                      </div>
                    ))}
                  </dl>
                ) : null}
                {checkout.instructions ? <p className="text-sm">{checkout.instructions}</p> : null}
                {selected === "upi" || selected === "bank_transfer" ? (
                  <>
                    <div className="space-y-2">
                      <Label htmlFor="reference">Transaction reference</Label>
                      <Input
                        id="reference"
                        required
                        value={reference}
                        onChange={(changeEvent) => setReference(changeEvent.target.value)}
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="receipt">Receipt (optional, PNG, JPEG or PDF up to 2 MB)</Label>
                      <Input
                        id="receipt"
                        type="file"
                        accept="image/png,image/jpeg,application/pdf"
                        onChange={(changeEvent) => setReceipt(changeEvent.target.files?.[0] ?? null)}
                      />
                    </div>
                  </>
                ) : null}
                <Button type="submit" disabled={busy}>
                  {selected === "razorpay"
                    ? `Pay ${data.currency} ${data.total_amount}`
                    : selected === "cash"
                      ? "I will pay at the venue"
                      : "Submit payment details"}
                </Button>
              </form>
            )}
          </section>
        ) : null}

        {data.status === "pending_approval" ? <p>The organizer will review your registration.</p> : null}
        {data.status === "waitlisted" ? (
          <p>Your payment arrived after the package sold out. The organizer will contact you.</p>
        ) : null}
        {notice ? <p className="text-sm text-destructive">{notice}</p> : null}

        {data.tickets.length > 0 ? (
          <section className="space-y-4 rounded-3xl border bg-card p-6 shadow-sm">
            <h2 className="font-heading text-2xl">Tickets</h2>
            {data.tickets.map((ticket) => (
              <div key={ticket.id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border p-3">
                <div>
                  <p className="font-medium">{ticket.attendee_name}</p>
                  <p className="text-sm text-muted-foreground">{ticket.ticket_code}</p>
                </div>
                <div className="flex gap-2">
                  {(["pdf", "png"] as const).map((format) => (
                    <Button
                      key={format}
                      variant="outline"
                      onClick={() =>
                        download(`/tickets/${ticket.id}?format=${format}`, `${ticket.ticket_code}.${format}`)
                      }
                    >
                      {format.toUpperCase()}
                    </Button>
                  ))}
                </div>
              </div>
            ))}
            <Button onClick={() => download("/confirmation.pdf", `${data.registration_code}.pdf`)}>
              Download confirmation
            </Button>
          </section>
        ) : null}
        {data.status === "confirmed" ? <AttendeeExperience id={id} token={token} /> : null}
        <Button variant="ghost" onClick={() => run(() => load(token))} disabled={busy}>
          Refresh status
        </Button>
      </div>
    </main>
  );
}
