"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api, ApiError } from "@/lib/api";
import type { RegistrationRecord } from "@/lib/types";

export default function RegistrationDetailPage() {
  const params = useParams<{ eventId: string; registrationId: string }>();
  const queryClient = useQueryClient();
  const registration = useQuery({
    queryKey: ["registration", params.eventId, params.registrationId],
    queryFn: () => api<RegistrationRecord>(`/api/v1/events/${params.eventId}/registrations/${params.registrationId}`),
  });
  const update = useMutation({
    mutationFn: (status: string) =>
      api(`/api/v1/events/${params.eventId}/registrations/${params.registrationId}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["registration", params.eventId, params.registrationId] });
      toast.success("Registration updated");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to update registration"),
  });

  const money = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      api(`/api/v1/events/${params.eventId}/payments`, {
        method: "POST",
        body: JSON.stringify({ ...payload, registration_id: params.registrationId }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["registration", params.eventId, params.registrationId] });
      toast.success("Payment recorded");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to record payment"),
  });

  if (registration.isLoading) return <p>Loading registration...</p>;
  if (!registration.data) return <p className="text-destructive">Registration not found.</p>;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">{registration.data.registration_code}</p>
          <h1 className="mt-2 font-heading text-4xl">{registration.data.primary_name}</h1>
          <p className="mt-2 text-muted-foreground">{registration.data.package_name}</p>
        </div>
        <Badge>{registration.data.status}</Badge>
      </div>
      <div className="flex flex-wrap gap-2">
        {registration.data.status !== "confirmed" && registration.data.status !== "pending_payment" ? (
          <Button onClick={() => update.mutate("confirmed")}>Confirm</Button>
        ) : null}
        {registration.data.status !== "cancelled" ? (
          <Button variant="outline" onClick={() => update.mutate("cancelled")}>
            Cancel
          </Button>
        ) : null}
      </div>
      {registration.data.status === "pending_payment" ? (
        <form
          className="flex flex-wrap items-end gap-3 rounded-3xl border bg-card p-6 shadow-sm"
          onSubmit={(formEvent) => {
            formEvent.preventDefault();
            const form = new FormData(formEvent.currentTarget);
            money.mutate({ method: form.get("method"), reference: form.get("reference") || null });
          }}
        >
          <p className="w-full">
            Payment of {registration.data.currency} {registration.data.total_amount} is due. Record it once received.
          </p>
          <label className="text-sm">
            Method
            <select name="method" className="mt-1 h-9 w-full rounded-lg border bg-background px-3 text-sm">
              <option value="cash">Cash</option>
              <option value="upi">UPI</option>
              <option value="bank_transfer">Bank transfer</option>
              <option value="manual">Manual</option>
            </select>
          </label>
          <label className="text-sm">
            Reference
            <input name="reference" className="mt-1 h-9 w-full rounded-lg border bg-background px-3 text-sm" />
          </label>
          <Button type="submit" disabled={money.isPending}>
            Record payment
          </Button>
        </form>
      ) : null}
      <Card>
        <CardHeader>
          <CardTitle>Participants</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {registration.data.participants.map((participant) => (
            <div key={participant.id} className="flex items-center justify-between rounded-2xl border p-3">
              <div>
                <p className="font-medium">{participant.attendee?.full_name}</p>
                <p className="text-sm text-muted-foreground">
                  {participant.attendee?.attendee_code} · {participant.role}
                </p>
              </div>
              {participant.attendee ? (
                <Link className="text-sm underline" href={`/events/${params.eventId}/attendees/${participant.attendee.id}`}>
                  Open identity
                </Link>
              ) : null}
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
