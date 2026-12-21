"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api, ApiError } from "@/lib/api";
import type { Workspace } from "@/lib/types";

export default function WorkspacesPage() {
  const router = useRouter();
  const query = useQuery({
    queryKey: ["workspaces"],
    queryFn: () => api<{ items: Workspace[] }>("/api/v1/workspaces"),
  });

  async function selectWorkspace(workspace: Workspace) {
    await api("/api/v1/workspaces/select", {
      method: "POST",
      body: JSON.stringify({
        type: workspace.type,
        organization_id: workspace.type === "organization" ? workspace.id : undefined,
        event_id: workspace.type === "event" ? workspace.id : undefined,
      }),
    });
    router.push(workspace.href);
  }

  if (query.isLoading) return <p className="p-8">Loading workspaces...</p>;
  if (query.error) {
    const message = query.error instanceof ApiError ? query.error.message : "Unable to load workspaces";
    return (
      <div className="p-8">
        <p className="mb-4 text-destructive">{message}</p>
        <Button onClick={() => router.push("/login")}>Go to login</Button>
      </div>
    );
  }

  const items = query.data?.items ?? [];

  return (
    <div className="mx-auto max-w-3xl p-8">
      <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Eventora</p>
      <h1 className="mt-2 mb-6 font-heading text-4xl">Choose a workspace</h1>
      {items.length === 0 ? (
        <p className="text-muted-foreground">No workspaces are assigned to this account.</p>
      ) : (
        <div className="grid gap-4">
          {items.map((item) => (
            <Card key={`${item.type}-${item.id}`}>
              <CardHeader>
                <CardTitle className="font-heading text-2xl">{item.name}</CardTitle>
              </CardHeader>
              <CardContent className="flex items-center justify-between">
                <span className="text-sm capitalize text-muted-foreground">{item.type}</span>
                <Button onClick={() => selectWorkspace(item)}>Open</Button>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
