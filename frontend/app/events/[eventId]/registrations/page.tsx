"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import type { RegistrationRecord } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function RegistrationsPage() {
  const params = useParams<{ eventId: string }>();
  const registrations = useQuery({
    queryKey: ["registrations", params.eventId],
    queryFn: () => api<RegistrationRecord[]>(`/api/v1/events/${params.eventId}/registrations`),
  });

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Bookings</p>
          <h1 className="mt-2 font-heading text-4xl">Registrations</h1>
        </div>
        <Link href={`/events/${params.eventId}/registrations/new`} className={cn(buttonVariants())}>
          Add registration
        </Link>
      </div>
      <div className="rounded-3xl border bg-card p-4 shadow-sm">
        {registrations.isLoading ? <p>Loading registrations...</p> : null}
        {registrations.data?.length === 0 ? <p className="p-4 text-muted-foreground">No registrations yet.</p> : null}
        {registrations.data?.length ? (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Code</TableHead>
                <TableHead>Primary</TableHead>
                <TableHead>Package</TableHead>
                <TableHead>Type</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Payment</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {registrations.data.map((item) => (
                <TableRow key={item.id}>
                  <TableCell>
                    <Link className="underline" href={`/events/${params.eventId}/registrations/${item.id}`}>
                      {item.registration_code}
                    </Link>
                  </TableCell>
                  <TableCell>{item.primary_name}</TableCell>
                  <TableCell>{item.package_name}</TableCell>
                  <TableCell className="capitalize">{item.registration_type}</TableCell>
                  <TableCell>
                    <Badge variant="secondary">{item.status}</Badge>
                  </TableCell>
                  <TableCell>{item.payment_status}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : null}
      </div>
    </div>
  );
}
