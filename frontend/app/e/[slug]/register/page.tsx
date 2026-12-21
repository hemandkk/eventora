"use client";

import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { emptyPerson, personPayload, RegistrationFields, type PersonDraft } from "@/components/registration-fields";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { fetchPublicMicrosite, fetchPublicRegistration, submitPublicRegistration } from "@/lib/public-api";
import type { PublicMicrosite, PublicRegistrationOptions, RegistrationRecord } from "@/lib/types";

export default function PublicRegisterPage() {
  const params = useParams<{ slug: string }>();
  const [site, setSite] = useState<PublicMicrosite | null>(null);
  const [options, setOptions] = useState<PublicRegistrationOptions | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [packageId, setPackageId] = useState("");
  const [primary, setPrimary] = useState<PersonDraft>(emptyPerson());
  const [companions, setCompanions] = useState<PersonDraft[]>([]);
  const [result, setResult] = useState<RegistrationRecord | null>(null);
  const [pending, setPending] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([fetchPublicMicrosite(params.slug), fetchPublicRegistration(params.slug)])
      .then(([microsite, registration]) => {
        if (!microsite || !registration) {
          setError("This event is not available for registration.");
          return;
        }
        setSite(microsite);
        setOptions(registration);
        setPackageId(registration.packages[0]?.id ?? "");
      })
      .catch(() => setError("Unable to load registration."));
  }, [params.slug]);

  const selected = useMemo(
    () => options?.packages.find((item) => item.id === packageId) ?? options?.packages[0],
    [options, packageId],
  );

  if (error) {
    return <main className="mx-auto max-w-xl p-8 text-destructive">{error}</main>;
  }
  if (!site || !options) {
    return <main className="p-8">Loading registration...</main>;
  }

  const branding = site.branding;

  return (
    <main
      className="min-h-screen px-6 py-12 md:px-16"
      style={{ background: branding.background_color, color: branding.text_color }}
    >
      <a href={site.event.public_path} className="text-sm underline">
        Back to {site.event.title}
      </a>
      <h1 className="mt-6 font-heading text-5xl" style={{ color: branding.primary_color }}>
        Register
      </h1>
      {!options.registration_open ? (
        <p className="mt-6 max-w-xl">Registration is currently closed for this event.</p>
      ) : result ? (
        <section className="mt-8 max-w-xl space-y-3 rounded-3xl border bg-white/70 p-6">
          <h2 className="font-heading text-3xl">You are registered</h2>
          <p>Registration code {result.registration_code}</p>
          <p>Status: {result.status.replaceAll("_", " ")}</p>
          <ul className="space-y-1 text-sm">
            {result.participants.map((participant) => (
              <li key={participant.id}>
                {participant.attendee?.full_name} · {participant.attendee?.attendee_code} · {participant.role}
              </li>
            ))}
          </ul>
        </section>
      ) : (
        <form
          className="mt-8 max-w-2xl space-y-6 rounded-3xl border bg-white/70 p-6"
          onSubmit={async (event) => {
            event.preventDefault();
            if (!selected) return;
            setPending(true);
            setSubmitError(null);
            try {
              const created = (await submitPublicRegistration(
                params.slug,
                {
                  package_id: selected.id,
                  primary: personPayload(primary),
                  companions: companions.map(personPayload),
                  registration_type: "online",
                },
                crypto.randomUUID(),
              )) as RegistrationRecord;
              setResult(created);
            } catch (submitError) {
              setSubmitError(submitError instanceof Error ? submitError.message : "Unable to register");
            } finally {
              setPending(false);
            }
          }}
        >
          <div className="space-y-2">
            <Label htmlFor="package">Package</Label>
            <select
              id="package"
              className="h-9 w-full rounded-lg border bg-background px-3 text-sm"
              value={selected?.id ?? ""}
              onChange={(event) => setPackageId(event.target.value)}
            >
              {options.packages.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name} · {item.currency} {item.price}
                </option>
              ))}
            </select>
          </div>
          {Number(selected?.price ?? 0) > 0 ? (
            <p className="text-sm text-muted-foreground">Paid packages stay pending until payment opens in the next phase.</p>
          ) : null}
          <RegistrationFields
            prefix="primary"
            person={primary}
            onChange={(updater) => setPrimary(updater)}
            fields={options.form?.fields ?? []}
            role="primary"
          />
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
                fields={options.form?.fields ?? []}
                role="companion"
              />
            </div>
          ))}
          {selected && companions.length < selected.companion_limit ? (
            <Button type="button" variant="outline" onClick={() => setCompanions((current) => [...current, emptyPerson()])}>
              Add companion
            </Button>
          ) : null}
          {submitError ? <p className="text-sm text-destructive">{submitError}</p> : null}
          <Button type="submit" disabled={pending}>
            Submit registration
          </Button>
        </form>
      )}
    </main>
  );
}
