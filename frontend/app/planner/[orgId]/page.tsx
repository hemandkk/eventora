"use client";

export const instant = false;


import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";

export default function PlannerDashboardPage() {
  const params = useParams<{ orgId: string }>();
  const query = useQuery({
    queryKey: ["planner-dashboard", params.orgId],
    queryFn: () =>
      api<{
        events: number;
        members: number;
        notes: Record<string, string>;
      }>(`/api/v1/organizations/${params.orgId}/dashboard`),
  });

  if (query.isLoading) return <p>Loading dashboard...</p>;
  if (query.error || !query.data) return <p className="text-destructive">Unable to load planner dashboard.</p>;

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Planner dashboard</h1>
      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Events</CardTitle>
          </CardHeader>
          <CardContent className="text-3xl font-semibold">{query.data.events}</CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Team members</CardTitle>
          </CardHeader>
          <CardContent className="text-3xl font-semibold">{query.data.members}</CardContent>
        </Card>
      </div>
      <p className="text-sm text-muted-foreground">
        Registrations, attendees, and revenue will appear after those modules are implemented.
      </p>
    </div>
  );
}
