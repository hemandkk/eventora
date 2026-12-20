"use client";

import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";

type Dashboard = {
  total_planners: number;
  active_planners: number;
  suspended_planners: number;
  total_events: number;
  total_users: number;
  notes: Record<string, string>;
};

export default function PlatformDashboardPage() {
  const query = useQuery({
    queryKey: ["platform-dashboard"],
    queryFn: () => api<Dashboard>("/api/v1/platform/dashboard"),
  });

  if (query.isLoading) {
    return (
      <div className="grid gap-4 md:grid-cols-3">
        <Skeleton className="h-28" />
        <Skeleton className="h-28" />
        <Skeleton className="h-28" />
      </div>
    );
  }
  if (query.error || !query.data) {
    return <p className="text-destructive">Unable to load the platform dashboard.</p>;
  }

  const cards = [
    ["Planners", query.data.total_planners],
    ["Active planners", query.data.active_planners],
    ["Suspended planners", query.data.suspended_planners],
    ["Events", query.data.total_events],
    ["Users", query.data.total_users],
  ];

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Platform dashboard</h1>
      <div className="grid gap-4 md:grid-cols-3">
        {cards.map(([label, value]) => (
          <Card key={label}>
            <CardHeader>
              <CardTitle className="text-sm text-muted-foreground">{label}</CardTitle>
            </CardHeader>
            <CardContent className="text-3xl font-semibold">{value}</CardContent>
          </Card>
        ))}
      </div>
      <p className="text-sm text-muted-foreground">
        Registration and revenue metrics become available in later phases.
      </p>
    </div>
  );
}
