"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

export default function PlannerDashboardPage() {
  const params = useParams<{ orgId: string }>();
  const query = useQuery({
    queryKey: ["planner-dashboard", params.orgId],
    queryFn: () =>
      api<{
        events: number;
        members: number;
        registrations: number;
        attendees: number;
        revenue: { currency: string; amount: string }[];
      }>(`/api/v1/organizations/${params.orgId}/dashboard`),
  });

  if (query.isLoading) return <p>Loading dashboard...</p>;
  if (query.error || !query.data) return <p className="text-destructive">Unable to load planner dashboard.</p>;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Planner workspace</p>
          <h1 className="mt-2 font-heading text-4xl">Dashboard</h1>
        </div>
        <Link href={`/planner/${params.orgId}/events/new`} className={cn(buttonVariants())}>
          Create event
        </Link>
      </div>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardHeader>
            <CardTitle>Events</CardTitle>
          </CardHeader>
          <CardContent className="font-heading text-4xl">{query.data.events}</CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Team members</CardTitle>
          </CardHeader>
          <CardContent className="font-heading text-4xl">{query.data.members}</CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Registrations</CardTitle>
          </CardHeader>
          <CardContent className="font-heading text-4xl">{query.data.registrations}</CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Attendees</CardTitle>
          </CardHeader>
          <CardContent className="font-heading text-4xl">{query.data.attendees}</CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Net revenue</CardTitle>
          </CardHeader>
          <CardContent className="font-heading text-4xl">
            {query.data.revenue.length
              ? query.data.revenue.map((item) => <p key={item.currency}>{item.currency} {item.amount}</p>)
              : "0"}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
