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
        {registration.data.status !== "confirmed" ? (
          <Button onClick={() => update.mutate("confirmed")}>Confirm</Button>
        ) : null}
        {registration.data.status !== "cancelled" ? (
          <Button variant="outline" onClick={() => update.mutate("cancelled")}>
            Cancel
          </Button>
        ) : null}
      </div>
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
