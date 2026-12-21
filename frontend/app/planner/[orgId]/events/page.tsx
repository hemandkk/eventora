"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import type { EventItem } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function PlannerEventsPage() {
  const params = useParams<{ orgId: string }>();
  const events = useQuery({
    queryKey: ["events", params.orgId],
    queryFn: () => api<EventItem[]>(`/api/v1/organizations/${params.orgId}/events`),
  });

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Planner workspace</p>
          <h1 className="mt-2 font-heading text-4xl">Events</h1>
          <p className="mt-2 max-w-2xl text-muted-foreground">
            Create an independent event website with its own branding, team, and public page.
          </p>
        </div>
        <Link href={`/planner/${params.orgId}/events/new`} className={cn(buttonVariants())}>
          Create event
        </Link>
      </div>
      {events.isLoading ? <p>Loading events...</p> : null}
      {events.error ? <p className="text-destructive">Unable to load events.</p> : null}
      {events.data?.length ? (
        <div className="grid gap-4 md:grid-cols-2">
          {events.data.map((event) => (
            <Card key={event.id}>
              <CardHeader className="flex flex-row items-start justify-between gap-3">
                <div>
                  <CardTitle className="font-heading text-2xl">{event.title}</CardTitle>
                  <p className="mt-1 text-sm text-muted-foreground">/{event.slug}</p>
                </div>
                <Badge variant={event.status === "published" ? "default" : "secondary"}>{event.status}</Badge>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-2">
                <Link href={`/events/${event.id}`} className={cn(buttonVariants({ variant: "outline" }))}>
                  Open workspace
                </Link>
                {event.status === "published" ? (
                  <Link href={`/e/${event.slug}`} className={cn(buttonVariants({ variant: "ghost" }))}>
                    View website
                  </Link>
                ) : null}
              </CardContent>
            </Card>
          ))}
        </div>
      ) : null}
      {events.data && events.data.length === 0 ? (
        <Card>
          <CardContent className="py-10">
            <p className="font-heading text-2xl">No events yet</p>
            <p className="mt-2 text-muted-foreground">Start with the creation wizard to publish the first microsite.</p>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
