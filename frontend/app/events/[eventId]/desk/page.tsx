"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { AttendeePhoto } from "@/components/attendee-photo";
import { emptyPerson, personPayload, RegistrationFields, type PersonDraft } from "@/components/registration-fields";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, apiForm, ApiError } from "@/lib/api";
import { clock, printBadges, type CounterPerson, type CounterRegistration, loadError } from "@/lib/onsite";
import { humanize, METHOD_LABELS } from "@/lib/payments";
import type { PublicRegistrationOptions, RegistrationPackage } from "@/lib/types";
import { cn } from "@/lib/utils";

type Permissions = { collect: boolean; print: boolean; undo: boolean; photo: boolean };
type Options = { packages: RegistrationPackage[]; form: PublicRegistrationOptions["form"]; can_collect: boolean };

const COUNTER_METHODS = ["cash", "upi", "bank_transfer", "manual"];
const selectClass = "h-9 w-full rounded-lg border bg-background px-3 text-sm";
const describe = (error: unknown) => (error instanceof ApiError ? error.message : "Something went wrong");

function PaymentFields() {
  return (
    <>
      <label className="text-sm">
        Method
        <select name="method" className={cn(selectClass, "mt-1")}>
          {COUNTER_METHODS.map((method) => (
            <option key={method} value={method}>
              {method === "cash" ? "Cash" : METHOD_LABELS[method]}
            </option>
          ))}
        </select>
      </label>
      <label className="text-sm">
        Reference (optional)
        <Input name="reference" className="mt-1" />
      </label>
    </>
  );
}

function Person({
  eventId,
  person,
  permissions,
  onChange,
}: {
  eventId: string;
  person: CounterPerson;
  permissions: Permissions;
  onChange: () => void;
}) {
  const [photoVersion, setPhotoVersion] = useState(0);
  const act = useMutation({
    mutationFn: (action: () => Promise<unknown>) => action(),
    onSuccess: onChange,
    onError: (error) => toast.error(describe(error)),
  });
  const base = `/api/v1/events/${eventId}`;

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border p-3">
      <div className="flex items-center gap-3">
        {person.has_photo || photoVersion ? (
          <AttendeePhoto
            eventId={eventId}
            attendeeId={person.attendee_id}
            version={photoVersion}
            className="size-14 rounded-xl object-cover"
          />
        ) : null}
        <div>
          <p className="font-medium">{person.name}</p>
          <p className="text-sm text-muted-foreground">
            {[person.attendee_code, person.ticket_code, person.company, person.email, person.phone]
              .filter(Boolean)
              .join(" · ")}
          </p>
          <p className="text-sm">
            {person.checked_in_at ? `Checked in at ${clock(person.checked_in_at)}` : "Not checked in"}
            {person.badges_printed ? ` · badge printed ${person.badges_printed}×` : ""}
          </p>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {permissions.photo ? (
          <label className={cn(buttonVariants({ variant: "ghost" }), "cursor-pointer")}>
            {person.has_photo ? "Replace photo" : "Add photo"}
            <input
              type="file"
              accept="image/png,image/jpeg"
              capture="environment"
              className="sr-only"
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (!file) return;
                const form = new FormData();
                form.append("file", file);
                act.mutate(async () => {
                  const response = await apiForm(`${base}/onsite/attendees/${person.attendee_id}/photo`, form, {}, "PUT");
                  setPhotoVersion((value) => value + 1);
                  return response;
                });
              }}
            />
          </label>
        ) : null}
        {person.ticket_id && permissions.photo ? (
          <Button
            variant="ghost"
            disabled={act.isPending}
            onClick={() => {
              // A USB card reader types the number and presses Enter in this prompt.
              const uid = window.prompt("Tap the card on the reader, or type its number");
              if (uid?.trim()) {
                act.mutate(async () => {
                  await api(`${base}/tickets/${person.ticket_id}/card`, {
                    method: "PUT",
                    body: JSON.stringify({ uid: uid.trim() }),
                  });
                  toast.success(`Card linked to ${person.name}`);
                });
              }
            }}
          >
            Link RFID card
          </Button>
        ) : null}
        {person.ticket_id && permissions.print ? (
          <Button variant="outline" disabled={act.isPending} onClick={() => act.mutate(() => printBadges(eventId, [person.ticket_id!]))}>
            Print badge
          </Button>
        ) : null}
        {person.ticket_id && !person.checked_in_at ? (
          <Button
            disabled={act.isPending}
            onClick={() =>
              act.mutate(async () => {
                const result = await api<{ result: string; denial_reason: string | null }>(`${base}/check-ins/scan`, {
                  method: "POST",
                  body: JSON.stringify({
                    code: person.ticket_code,
                    station: localStorage.getItem("eventora_station") || "Help desk",
                    idempotency_key: crypto.randomUUID(),
                  }),
                });
                if (result.result !== "granted") throw new ApiError(409, result.result, result.denial_reason ?? "Denied");
                toast.success(`${person.name} checked in`);
              })
            }
          >
            Check in
          </Button>
        ) : null}
        {person.check_in_id && permissions.undo ? (
          <Button
            variant="ghost"
            onClick={() => {
              const reason = window.prompt("Reason for undoing this check-in");
              if (reason) {
                act.mutate(() =>
                  api(`${base}/check-ins/${person.check_in_id}/undo`, { method: "POST", body: JSON.stringify({ reason }) }),
                );
              }
            }}
          >
            Undo check-in
          </Button>
        ) : null}
      </div>
    </div>
  );
}

function RegistrationCard({
  eventId,
  registration,
  permissions,
  onChange,
}: {
  eventId: string;
  registration: CounterRegistration;
  permissions: Permissions;
  onChange: () => void;
}) {
  const collect = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      api(`/api/v1/events/${eventId}/onsite/registrations/${registration.id}/payments`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      toast.success("Payment recorded");
      onChange();
    },
    onError: (error) => toast.error(describe(error)),
  });
  const tickets = registration.participants.flatMap((person) => (person.ticket_id ? [person.ticket_id] : []));

  return (
    <section className="space-y-3 rounded-3xl border bg-card p-6 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-heading text-2xl">
          {registration.registration_code} · {registration.package_name}
        </h2>
        <div className="flex items-center gap-2">
          <Badge>{humanize(registration.status)}</Badge>
          {permissions.print && tickets.length > 1 ? (
            <Button
              variant="outline"
              onClick={() => printBadges(eventId, tickets).then(onChange, (error) => toast.error(describe(error)))}
            >
              Print all badges
            </Button>
          ) : null}
        </div>
      </div>
      {registration.status === "pending_payment" ? (
        registration.awaiting_verification ? (
          <p className="text-sm">A submitted payment is awaiting verification by finance.</p>
        ) : permissions.collect ? (
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(event) => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              collect.mutate({ method: form.get("method"), reference: form.get("reference") || null });
            }}
          >
            <PaymentFields />
            <Button type="submit" disabled={collect.isPending}>
              Collect {registration.currency} {registration.total_amount}
            </Button>
          </form>
        ) : (
          <p className="text-sm">
            {registration.currency} {registration.total_amount} is due. Send them to a payment counter.
          </p>
        )
      ) : null}
      {registration.participants.map((person) => (
        <Person key={person.participant_id} eventId={eventId} person={person} permissions={permissions} onChange={onChange} />
      ))}
    </section>
  );
}

function WalkIn({ eventId, options, onDone }: { eventId: string; options: Options; onDone: (code: string) => void }) {
  const [packageId, setPackageId] = useState(options.packages[0]?.id ?? "");
  const [primary, setPrimary] = useState<PersonDraft>(emptyPerson());
  const [companions, setCompanions] = useState<PersonDraft[]>([]);
  const [attempt, setAttempt] = useState(() => crypto.randomUUID());
  const selected = options.packages.find((item) => item.id === packageId);
  const paid = Number(selected?.price ?? 0) > 0;
  const register = useMutation({
    mutationFn: (payment: Record<string, unknown> | null) =>
      api<CounterRegistration>(`/api/v1/events/${eventId}/onsite/registrations`, {
        method: "POST",
        headers: { "Idempotency-Key": attempt },
        body: JSON.stringify({
          package_id: packageId,
          primary: personPayload(primary),
          companions: companions.map(personPayload),
          payment,
        }),
      }),
    onSuccess: (data) => {
      toast.success(`${data.registration_code} registered`);
      setPrimary(emptyPerson());
      setCompanions([]);
      setAttempt(crypto.randomUUID());
      onDone(data.registration_code);
    },
    onError: (error) => toast.error(describe(error)),
  });

  return (
    <form
      className="space-y-6 rounded-3xl border bg-card p-6 shadow-sm"
      onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const method = form.get("method");
        register.mutate(method ? { method, reference: form.get("reference") || null } : null);
      }}
    >
      <h2 className="font-heading text-2xl">Walk-in registration</h2>
      <div className="space-y-2">
        <Label htmlFor="walkin-package">Package</Label>
        <select id="walkin-package" className={selectClass} value={packageId} onChange={(event) => setPackageId(event.target.value)}>
          {options.packages.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name} · {item.currency} {item.price}
            </option>
          ))}
        </select>
      </div>
      <RegistrationFields prefix="walkin" person={primary} onChange={setPrimary} fields={options.form?.fields ?? []} role="primary" />
      {companions.map((companion, index) => (
        <div key={index} className="space-y-3 rounded-2xl border p-4">
          <div className="flex items-center justify-between">
            <h3 className="font-heading text-xl">Companion {index + 1}</h3>
            <Button type="button" variant="ghost" onClick={() => setCompanions((list) => list.filter((_, item) => item !== index))}>
              Remove
            </Button>
          </div>
          <RegistrationFields
            prefix={`walkin-companion-${index}`}
            person={companion}
            onChange={(updater) => setCompanions((list) => list.map((item, i) => (i === index ? updater(item) : item)))}
            fields={options.form?.fields ?? []}
            role="companion"
          />
        </div>
      ))}
      {selected && companions.length < selected.companion_limit ? (
        <Button type="button" variant="outline" onClick={() => setCompanions((list) => [...list, emptyPerson()])}>
          Add companion
        </Button>
      ) : null}
      {paid && options.can_collect ? (
        <div className="flex flex-wrap items-end gap-3">
          <p className="w-full text-sm">
            Collect {selected?.currency} {Number(selected?.price) * (1 + companions.length)} before submitting.
          </p>
          <PaymentFields />
        </div>
      ) : paid ? (
        <p className="text-sm">The registration stays pending until a payment counter collects the money.</p>
      ) : null}
      <Button type="submit" disabled={register.isPending || !packageId}>
        {paid && options.can_collect ? "Register and record payment" : "Register"}
      </Button>
    </form>
  );
}

export default function OnsiteDeskPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [walkIn, setWalkIn] = useState(false);
  const base = `/api/v1/events/${params.eventId}/onsite`;
  const results = useQuery({
    queryKey: ["onsite-lookup", params.eventId, query],
    queryFn: () =>
      api<{ registrations: CounterRegistration[]; permissions: Permissions }>(`${base}/lookup?q=${encodeURIComponent(query)}`),
  });
  const options = useQuery({
    queryKey: ["onsite-options", params.eventId],
    queryFn: () => api<Options>(`${base}/options`),
    retry: false,
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["onsite-lookup", params.eventId] });

  if (results.isError) return <p className="text-destructive">{loadError(results.error, "the on-site desk")}</p>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Venue</p>
          <h1 className="mt-2 font-heading text-4xl">On-site desk</h1>
        </div>
        {options.data ? (
          <Button variant={walkIn ? "outline" : "default"} onClick={() => setWalkIn((open) => !open)}>
            {walkIn ? "Close walk-in form" : "New walk-in"}
          </Button>
        ) : null}
      </div>
      {walkIn && options.data ? (
        <WalkIn
          eventId={params.eventId}
          options={options.data}
          onDone={(code) => {
            setWalkIn(false);
            setSearch(code);
            setQuery(code);
            refresh();
          }}
        />
      ) : null}
      <form
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          setQuery(search.trim());
          refresh();
        }}
      >
        <Input
          aria-label="Find an attendee"
          placeholder="Name, email, phone, ticket or registration code"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <Button type="submit">Find</Button>
      </form>
      {query.length >= 2 && results.data?.registrations.length === 0 ? (
        <p className="text-muted-foreground">No registration matches. Use New walk-in to register them.</p>
      ) : null}
      {results.data?.registrations.map((registration) => (
        <RegistrationCard
          key={registration.id}
          eventId={params.eventId}
          registration={registration}
          permissions={results.data.permissions}
          onChange={refresh}
        />
      ))}
    </div>
  );
}
