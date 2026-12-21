"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { emptyPerson, personPayload, RegistrationFields, type PersonDraft } from "@/components/registration-fields";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { api, ApiError } from "@/lib/api";
import type { RegistrationForm, RegistrationPackage, RegistrationRecord } from "@/lib/types";

export default function NewRegistrationPage() {
  const params = useParams<{ eventId: string }>();
  const router = useRouter();
  const packages = useQuery({
    queryKey: ["packages", params.eventId],
    queryFn: () => api<RegistrationPackage[]>(`/api/v1/events/${params.eventId}/packages`),
  });
  const form = useQuery({
    queryKey: ["form", params.eventId],
    queryFn: () => api<RegistrationForm>(`/api/v1/events/${params.eventId}/forms`),
  });
  const [packageId, setPackageId] = useState("");
  const [primary, setPrimary] = useState<PersonDraft>(emptyPerson());
  const [companions, setCompanions] = useState<PersonDraft[]>([]);
  const [complimentary, setComplimentary] = useState(false);
  const selected = packages.data?.find((item) => item.id === packageId) ?? packages.data?.[0];
  const create = useMutation({
    mutationFn: () =>
      api<RegistrationRecord>(`/api/v1/events/${params.eventId}/registrations`, {
        method: "POST",
        body: JSON.stringify({
          package_id: selected?.id,
          primary: personPayload(primary),
          companions: companions.map(personPayload),
          registration_type: complimentary ? "complimentary" : "admin",
          complimentary,
        }),
      }),
    onSuccess: (registration) => {
      toast.success("Registration created");
      router.push(`/events/${params.eventId}/registrations/${registration.id}`);
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to create registration"),
  });

  if (!packages.data || !form.data) return <p>Loading registration form...</p>;

  return (
    <form
      className="max-w-3xl space-y-6 rounded-3xl border bg-card p-6 shadow-sm"
      onSubmit={(event) => {
        event.preventDefault();
        create.mutate();
      }}
    >
      <h1 className="font-heading text-4xl">Admin registration</h1>
      <div className="space-y-2">
        <Label htmlFor="package">Package</Label>
        <select
          id="package"
          className="h-9 w-full rounded-lg border bg-background px-3 text-sm"
          value={selected?.id ?? ""}
          onChange={(event) => setPackageId(event.target.value)}
        >
          {packages.data.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
            </option>
          ))}
        </select>
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={complimentary} onChange={(event) => setComplimentary(event.target.checked)} />
        Complimentary registration
      </label>
      <RegistrationFields prefix="primary" person={primary} onChange={(updater) => setPrimary(updater)} fields={form.data.fields} role="primary" />
      {companions.map((companion, index) => (
        <div key={`companion-${index}`} className="space-y-3 rounded-2xl border p-4">
          <div className="flex items-center justify-between">
            <h2 className="font-heading text-2xl">Companion {index + 1}</h2>
            <Button type="button" variant="ghost" onClick={() => setCompanions((current) => current.filter((_, item) => item !== index))}>
              Remove
            </Button>
          </div>
          <RegistrationFields
            prefix={`companion-${index}`}
            person={companion}
            onChange={(updater) =>
              setCompanions((current) => current.map((item, itemIndex) => (itemIndex === index ? updater(item) : item)))
            }
            fields={form.data.fields}
            role="companion"
          />
        </div>
      ))}
      {selected && companions.length < selected.companion_limit ? (
        <Button type="button" variant="outline" onClick={() => setCompanions((current) => [...current, emptyPerson()])}>
          Add companion
        </Button>
      ) : null}
      <Button type="submit" disabled={create.isPending}>
        Create registration
      </Button>
    </form>
  );
}
