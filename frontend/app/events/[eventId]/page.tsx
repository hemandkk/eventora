"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api, ApiError } from "@/lib/api";
import type { EventItem } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function EventOverviewPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const event = useQuery({
    queryKey: ["event", params.eventId],
    queryFn: () => api<EventItem>(`/api/v1/events/${params.eventId}`),
  });
  const publish = useMutation({
    mutationFn: () => api<EventItem>(`/api/v1/events/${params.eventId}/publish`, { method: "POST" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["event", params.eventId] });
      toast.success("Event website published");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to publish"),
  });
  const unpublish = useMutation({
    mutationFn: () => api<EventItem>(`/api/v1/events/${params.eventId}/unpublish`, { method: "POST" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["event", params.eventId] });
      toast.success("Event unpublished");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to unpublish"),
  });

  if (event.isLoading) return <p>Loading event...</p>;
  if (event.error || !event.data) return <p className="text-destructive">You do not have access to this event.</p>;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Event workspace</p>
          <h1 className="mt-2 font-heading text-4xl">{event.data.title}</h1>
          <p className="mt-2 text-muted-foreground">{event.data.description || "No description yet."}</p>
        </div>
        <Badge>{event.data.status}</Badge>
      </div>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardHeader>
            <CardTitle>Public slug</CardTitle>
          </CardHeader>
          <CardContent>/{event.data.slug}</CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Venue</CardTitle>
          </CardHeader>
          <CardContent>{event.data.venue || "Not set"}</CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Location</CardTitle>
          </CardHeader>
          <CardContent>{event.data.location || "Not set"}</CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Visibility</CardTitle>
          </CardHeader>
          <CardContent className="capitalize">{event.data.visibility}</CardContent>
        </Card>
      </div>
      <div className="flex flex-wrap gap-2">
        {event.data.status === "published" ? (
          <>
            <Link href={`/e/${event.data.slug}`} className={cn(buttonVariants())}>
              View public website
            </Link>
            <Button variant="outline" onClick={() => unpublish.mutate()}>
              Unpublish
            </Button>
          </>
        ) : (
          <Button onClick={() => publish.mutate()} disabled={publish.isPending}>
            Publish website
          </Button>
        )}
        <Link href={`/events/${event.data.id}/microsite`} className={cn(buttonVariants({ variant: "outline" }))}>
          Edit microsite
        </Link>
      </div>
    </div>
  );
}
