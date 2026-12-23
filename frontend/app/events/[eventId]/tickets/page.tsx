"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api, apiBlob, ApiError, saveBlob } from "@/lib/api";
import type { TicketRow } from "@/lib/payments";

export default function TicketsPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const base = `/api/v1/events/${params.eventId}/tickets`;
  const tickets = useQuery({ queryKey: ["tickets", params.eventId], queryFn: () => api<TicketRow[]>(base) });
  const act = useMutation({
    mutationFn: (path: string) => api<{ issued?: number }>(`${base}${path}`, { method: "POST" }),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ["tickets", params.eventId] });
      toast.success(data.issued === undefined ? "Ticket updated" : `${data.issued} tickets issued`);
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to update ticket"),
  });

  if (tickets.isLoading) return <p>Loading tickets...</p>;
  if (!tickets.data) return <p className="text-destructive">You do not have access to tickets.</p>;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Credentials</p>
          <h1 className="mt-2 font-heading text-4xl">Tickets</h1>
        </div>
        <Button variant="outline" disabled={act.isPending} onClick={() => act.mutate("/generate-missing")}>
          Generate missing tickets
        </Button>
      </div>
      {tickets.data.length === 0 ? <p className="text-muted-foreground">No tickets issued yet.</p> : null}
      <div className="space-y-3">
        {tickets.data.map((ticket) => (
          <div key={ticket.id} className="flex flex-wrap items-center justify-between gap-3 rounded-3xl border bg-card p-4 shadow-sm">
            <div>
              <p className="font-medium">
                {ticket.ticket_code} · {ticket.attendee_name}
              </p>
              <p className="text-sm text-muted-foreground">
                <Link className="underline" href={`/events/${params.eventId}/registrations/${ticket.registration_id}`}>
                  {ticket.registration_code}
                </Link>{" "}
                · {ticket.package_name} · design v{ticket.template_version_number}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge>{ticket.status}</Badge>
              {ticket.status === "active" ? (
                <>
                  {(["pdf", "png"] as const).map((format) => (
                    <Button
                      key={format}
                      variant="outline"
                      onClick={async () =>
                        saveBlob(
                          await apiBlob(`${base}/${ticket.id}/download?format=${format}`),
                          `${ticket.ticket_code}.${format}`,
                        )
                      }
                    >
                      {format.toUpperCase()}
                    </Button>
                  ))}
                  <Button variant="outline" onClick={() => act.mutate(`/${ticket.id}/reissue`)}>
                    Reissue
                  </Button>
                  <Button variant="ghost" onClick={() => act.mutate(`/${ticket.id}/revoke`)}>
                    Revoke
                  </Button>
                </>
              ) : null}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
