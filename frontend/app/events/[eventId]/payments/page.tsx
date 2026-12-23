"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api, apiBlob, ApiError, saveBlob } from "@/lib/api";
import { humanize, METHOD_LABELS, type PaymentOverview, type PaymentRow } from "@/lib/payments";

const RECEIVED = ["paid", "partially_refunded"];

function PaymentActions({ eventId, payment }: { eventId: string; payment: PaymentRow }) {
  const queryClient = useQueryClient();
  const [mode, setMode] = useState<"reject" | "refund" | null>(null);
  const [reason, setReason] = useState("");
  const [amount, setAmount] = useState("");
  const [cancel, setCancel] = useState(false);
  const base = `/api/v1/events/${eventId}/payments/${payment.id}`;
  const act = useMutation({
    mutationFn: ({ path, body }: { path: string; body?: unknown }) =>
      api(`${base}${path}`, { method: "POST", body: body ? JSON.stringify(body) : undefined }),
    onSuccess: () => {
      setMode(null);
      setReason("");
      queryClient.invalidateQueries({ queryKey: ["payments", eventId] });
      toast.success("Payment updated");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to update payment"),
  });
  const offlinePending = payment.status === "pending";
  const gatewayOpen = payment.method === "razorpay" && ["initiated", "authorized"].includes(payment.status);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {payment.receipts.map((receipt) => (
          <Button
            key={receipt.id}
            variant="ghost"
            onClick={async () => saveBlob(await apiBlob(`${base}/receipts/${receipt.id}`), receipt.file_name)}
          >
            Receipt: {receipt.file_name}
          </Button>
        ))}
        {offlinePending ? (
          <>
            <Button disabled={act.isPending} onClick={() => act.mutate({ path: "/verify" })}>
              Verify
            </Button>
            <Button variant="outline" onClick={() => setMode("reject")}>
              Reject
            </Button>
          </>
        ) : null}
        {RECEIVED.includes(payment.status) ? (
          <Button
            variant="outline"
            onClick={() => {
              setAmount(String(Number(payment.amount) - Number(payment.refunded_amount)));
              setMode("refund");
            }}
          >
            Refund
          </Button>
        ) : null}
        {gatewayOpen || (RECEIVED.includes(payment.status) && !payment.reconciled_at) ? (
          <Button variant="outline" disabled={act.isPending} onClick={() => act.mutate({ path: "/reconcile" })}>
            {gatewayOpen ? "Check with gateway" : "Mark reconciled"}
          </Button>
        ) : null}
      </div>
      {mode ? (
        <form
          className="flex flex-wrap items-center gap-2"
          onSubmit={(formEvent) => {
            formEvent.preventDefault();
            act.mutate(
              mode === "reject"
                ? { path: "/reject", body: { reason } }
                : { path: "/refunds", body: { amount, reason, cancel_registration: cancel } },
            );
          }}
        >
          {mode === "refund" ? (
            <Input
              className="w-32"
              type="number"
              step="0.01"
              min="0.01"
              aria-label="Refund amount"
              value={amount}
              onChange={(changeEvent) => setAmount(changeEvent.target.value)}
              required
            />
          ) : null}
          <Input
            className="w-64"
            placeholder="Reason"
            minLength={3}
            value={reason}
            onChange={(changeEvent) => setReason(changeEvent.target.value)}
            required
          />
          {mode === "refund" ? (
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={cancel} onChange={(changeEvent) => setCancel(changeEvent.target.checked)} />
              Cancel registration and tickets
            </label>
          ) : null}
          <Button type="submit" disabled={act.isPending}>
            Confirm {mode}
          </Button>
          <Button type="button" variant="ghost" onClick={() => setMode(null)}>
            Close
          </Button>
          {mode === "refund" && payment.method !== "razorpay" ? (
            <p className="w-full text-sm text-muted-foreground">
              This records a refund you have paid outside Eventora. No money is moved.
            </p>
          ) : null}
        </form>
      ) : null}
    </div>
  );
}

export default function PaymentsPage() {
  const params = useParams<{ eventId: string }>();
  const query = useQuery({
    queryKey: ["payments", params.eventId],
    queryFn: () => api<PaymentOverview>(`/api/v1/events/${params.eventId}/payments`),
  });

  if (query.isLoading) return <p>Loading payments...</p>;
  if (!query.data) return <p className="text-destructive">You do not have access to payments for this event.</p>;
  const data = query.data;
  const stats: [string, string][] = [
    ...data.totals.map((total): [string, string] => [`Net ${total.currency}`, total.net]),
    ["Awaiting verification", String(data.awaiting_verification)],
    ["Not reconciled", String(data.unreconciled)],
  ];

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Finance</p>
        <h1 className="mt-2 font-heading text-4xl">Payments</h1>
      </div>
      <div className="grid gap-4 md:grid-cols-3">
        {stats.map(([label, value]) => (
          <Card key={label}>
            <CardHeader>
              <CardTitle>{label}</CardTitle>
            </CardHeader>
            <CardContent className="font-heading text-3xl">{value}</CardContent>
          </Card>
        ))}
      </div>
      {data.issues.length > 0 ? (
        <section className="space-y-1 rounded-3xl border border-destructive/40 bg-card p-6 shadow-sm">
          <h2 className="font-heading text-2xl">Needs attention</h2>
          {data.issues.map((issue) => (
            <p key={`${issue.payment_id}-${issue.message}`} className="text-sm">
              {issue.message}
            </p>
          ))}
        </section>
      ) : null}
      {data.payments.length === 0 ? <p className="text-muted-foreground">No payments yet.</p> : null}
      <div className="space-y-4">
        {data.payments.map((payment) => (
          <div key={payment.id} className="space-y-3 rounded-3xl border bg-card p-6 shadow-sm">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <Link
                  className="font-medium underline"
                  href={`/events/${params.eventId}/registrations/${payment.registration_id}`}
                >
                  {payment.registration_code}
                </Link>
                <p className="text-sm text-muted-foreground">
                  {payment.payer_name} · {METHOD_LABELS[payment.method]}
                  {payment.external_reference ? ` · ${payment.external_reference}` : ""}
                  {payment.provider_payment_id ? ` · ${payment.provider_payment_id}` : ""}
                </p>
                {Number(payment.refunded_amount) > 0 ? (
                  <p className="text-sm">Refunded {payment.refunded_amount}</p>
                ) : null}
                {payment.rejection_reason ? <p className="text-sm">Rejected: {payment.rejection_reason}</p> : null}
              </div>
              <div className="flex items-center gap-2">
                <span className="font-heading text-2xl">
                  {payment.currency} {payment.amount}
                </span>
                <Badge>{humanize(payment.status)}</Badge>
              </div>
            </div>
            <PaymentActions eventId={params.eventId} payment={payment} />
          </div>
        ))}
      </div>
    </div>
  );
}
