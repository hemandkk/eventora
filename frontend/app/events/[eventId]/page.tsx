"use client";

export const instant = false;


import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { Suspense } from "react";
import { toast } from "sonner";
import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import type { EventItem, Member } from "@/lib/types";

function EventWorkspace() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const event = useQuery({
    queryKey: ["event", params.eventId],
    queryFn: () => api<EventItem>(`/api/v1/events/${params.eventId}`),
  });
  const members = useQuery({
    queryKey: ["event-members", params.eventId],
    queryFn: () => api<Member[]>(`/api/v1/events/${params.eventId}/members`),
    enabled: Boolean(event.data),
  });
  const addMember = useMutation({
    mutationFn: (payload: { email: string; role_code: string }) =>
      api(`/api/v1/events/${params.eventId}/members`, { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["event-members", params.eventId] });
      toast.success("Member added");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to add member"),
  });

  return (
    <AppShell title="Event" nav={[{ href: `/events/${params.eventId}`, label: "Membership" }]}>
      {event.isLoading ? <p>Loading event...</p> : null}
      {event.error ? <p className="text-destructive">You do not have access to this event.</p> : null}
      {event.data ? (
        <div className="space-y-6">
          <div>
            <h1 className="text-2xl font-semibold">{event.data.title}</h1>
            <p className="text-sm text-muted-foreground">Foundation workspace for event membership.</p>
          </div>
          <form
            className="flex max-w-xl gap-2"
            onSubmit={(formEvent) => {
              formEvent.preventDefault();
              const form = new FormData(formEvent.currentTarget);
              addMember.mutate({ email: String(form.get("email")), role_code: String(form.get("role_code")) });
            }}
          >
            <Input name="email" type="email" placeholder="Member email" required />
            <Input name="role_code" defaultValue="event_admin" />
            <Button type="submit">Add member</Button>
          </form>
          {members.data?.length ? (
            <ul className="space-y-2">
              {members.data.map((member) => (
                <li key={member.id} className="rounded-lg border bg-background p-3">
                  {member.full_name} · {member.email} · {member.roles.join(", ")}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-muted-foreground">No event members to display.</p>
          )}
        </div>
      ) : null}
    </AppShell>
  );
}

export default function EventWorkspacePage() {
  return (
    <Suspense fallback={<p className="p-8">Loading event...</p>}>
      <EventWorkspace />
    </Suspense>
  );
}
