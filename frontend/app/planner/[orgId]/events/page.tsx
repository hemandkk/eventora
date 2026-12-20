"use client";

export const instant = false;


import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import type { EventItem } from "@/lib/types";

export default function PlannerEventsPage() {
  const params = useParams<{ orgId: string }>();
  const queryClient = useQueryClient();
  const events = useQuery({
    queryKey: ["events", params.orgId],
    queryFn: () => api<EventItem[]>(`/api/v1/organizations/${params.orgId}/events`),
  });
  const create = useMutation({
    mutationFn: (title: string) =>
      api(`/api/v1/organizations/${params.orgId}/events`, { method: "POST", body: JSON.stringify({ title }) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["events", params.orgId] });
      toast.success("Event created");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to create event"),
  });

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Events</h1>
      <form
        className="flex max-w-xl gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          create.mutate(String(form.get("title")));
          event.currentTarget.reset();
        }}
      >
        <Input name="title" placeholder="Event title" required />
        <Button type="submit">Create stub event</Button>
      </form>
      {events.data?.length ? (
        <ul className="space-y-2">
          {events.data.map((event) => (
            <li key={event.id} className="rounded-lg border bg-background p-3">
              <Link className="underline" href={`/events/${event.id}`}>
                {event.title}
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-muted-foreground">No events yet. Phase 2 will add the full creation wizard.</p>
      )}
    </div>
  );
}
