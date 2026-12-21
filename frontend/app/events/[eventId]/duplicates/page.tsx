"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api, ApiError } from "@/lib/api";
import type { AttendeeMatch } from "@/lib/types";

export default function DuplicatesPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const matches = useQuery({
    queryKey: ["matches", params.eventId],
    queryFn: () => api<AttendeeMatch[]>(`/api/v1/events/${params.eventId}/attendees/matches`),
  });
  const decide = useMutation({
    mutationFn: ({ id, action }: { id: string; action: string }) =>
      api(`/api/v1/events/${params.eventId}/attendees/matches/${id}`, {
        method: "POST",
        body: JSON.stringify({ action }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["matches", params.eventId] });
      queryClient.invalidateQueries({ queryKey: ["attendees", params.eventId] });
      toast.success("Duplicate review saved");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to save review"),
  });

  const pending = matches.data?.filter((item) => item.status === "pending") ?? [];

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Review queue</p>
        <h1 className="mt-2 font-heading text-4xl">Duplicate attendees</h1>
        <p className="mt-2 max-w-2xl text-muted-foreground">
          Name similarity alone never merges identities. Review uncertain email or phone matches before combining records.
        </p>
      </div>
      {matches.isLoading ? <p>Loading matches...</p> : null}
      {pending.length === 0 && !matches.isLoading ? <p className="text-muted-foreground">No pending duplicate reviews.</p> : null}
      <div className="grid gap-4">
        {pending.map((match) => (
          <Card key={match.id}>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>
                {match.left_name} / {match.right_name}
              </CardTitle>
              <Badge>Score {match.score}</Badge>
            </CardHeader>
            <CardContent className="space-y-4">
              <p className="text-sm text-muted-foreground">
                Signals: {Object.keys(match.signals).filter((key) => match.signals[key]).join(", ") || "none"}
              </p>
              <div className="flex flex-wrap gap-2">
                <Button onClick={() => decide.mutate({ id: match.id, action: "reuse" })}>Merge into first record</Button>
                <Button variant="outline" onClick={() => decide.mutate({ id: match.id, action: "created_new" })}>
                  Keep separate
                </Button>
                <Button variant="ghost" onClick={() => decide.mutate({ id: match.id, action: "skipped" })}>
                  Skip
                </Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
