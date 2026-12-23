"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError } from "@/lib/api";
import { METHOD_LABELS } from "@/lib/payments";

type Settings = {
  enabled_methods: string[];
  upi_id: string | null;
  upi_payee_name: string | null;
  bank: Record<string, string> | null;
  instructions: string | null;
  razorpay: {
    mode: string;
    key_id: string;
    is_active: boolean;
    has_key_secret: boolean;
    has_webhook_secret: boolean;
  } | null;
  webhook_path: string;
};

const METHODS = ["razorpay", "upi", "bank_transfer", "cash"];
const BANK_FIELDS = [
  ["account_name", "Account name"],
  ["account_number", "Account number"],
  ["ifsc", "IFSC"],
  ["bank_name", "Bank name"],
];

function Field({ name, label, ...props }: { name: string; label: string } & React.ComponentProps<typeof Input>) {
  return (
    <div className="space-y-2">
      <Label htmlFor={name}>{label}</Label>
      <Input id={name} name={name} {...props} />
    </div>
  );
}

export default function PaymentSettingsPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const path = `/api/v1/events/${params.eventId}/payment-settings`;
  const query = useQuery({ queryKey: ["payment-settings", params.eventId], queryFn: () => api<Settings>(path) });
  const save = useMutation({
    mutationFn: (payload: unknown) => api<Settings>(path, { method: "PUT", body: JSON.stringify(payload) }),
    onSuccess: (data) => {
      queryClient.setQueryData(["payment-settings", params.eventId], data);
      toast.success("Payment settings saved");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to save settings"),
  });

  if (query.isLoading) return <p>Loading payment settings...</p>;
  if (!query.data) return <p className="text-destructive">You do not have access to payment settings.</p>;
  const data = query.data;
  const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Finance</p>
        <h1 className="mt-2 font-heading text-4xl">Payment setup</h1>
        <p className="mt-2 text-muted-foreground">Secrets are encrypted and are never shown again after saving.</p>
      </div>
      <form
        key={query.dataUpdatedAt}
        className="space-y-6"
        onSubmit={(formEvent) => {
          formEvent.preventDefault();
          const form = new FormData(formEvent.currentTarget);
          const text = (name: string) => String(form.get(name) ?? "").trim();
          const keyId = text("key_id");
          save.mutate({
            enabled_methods: form.getAll("method"),
            upi_id: text("upi_id") || null,
            upi_payee_name: text("upi_payee_name") || null,
            bank: Object.fromEntries(BANK_FIELDS.map(([key]) => [key, text(key)])),
            instructions: text("instructions") || null,
            razorpay: keyId
              ? {
                  mode: keyId.startsWith("rzp_live_") ? "live" : "test",
                  key_id: keyId,
                  key_secret: text("key_secret") || null,
                  webhook_secret: text("webhook_secret") || null,
                  is_active: true,
                }
              : null,
          });
        }}
      >
        <fieldset className="space-y-3 rounded-3xl border bg-card p-6 shadow-sm">
          <legend className="sr-only">Enabled methods</legend>
          <h2 className="font-heading text-2xl">Methods offered to registrants</h2>
          {METHODS.map((method) => (
            <label key={method} className="flex items-center gap-2 text-sm">
              <input type="checkbox" name="method" value={method} defaultChecked={data.enabled_methods.includes(method)} />
              {METHOD_LABELS[method]}
            </label>
          ))}
          <Field name="instructions" label="Instructions shown at checkout" defaultValue={data.instructions ?? ""} />
        </fieldset>
        <section className="grid gap-4 rounded-3xl border bg-card p-6 shadow-sm md:grid-cols-2">
          <h2 className="font-heading text-2xl md:col-span-2">Razorpay</h2>
          <Field name="key_id" label="Key ID" defaultValue={data.razorpay?.key_id ?? ""} placeholder="rzp_test_..." />
          <Field
            name="key_secret"
            label="Key secret"
            type="password"
            autoComplete="new-password"
            placeholder={data.razorpay?.has_key_secret ? "Saved. Leave blank to keep" : ""}
          />
          <Field
            name="webhook_secret"
            label="Webhook secret"
            type="password"
            autoComplete="new-password"
            placeholder={data.razorpay?.has_webhook_secret ? "Saved. Leave blank to keep" : ""}
          />
          <p className="self-end break-all text-sm text-muted-foreground">
            Webhook URL: {apiUrl}
            {data.webhook_path}
          </p>
        </section>
        <section className="grid gap-4 rounded-3xl border bg-card p-6 shadow-sm md:grid-cols-2">
          <h2 className="font-heading text-2xl md:col-span-2">UPI</h2>
          <Field name="upi_id" label="UPI ID" defaultValue={data.upi_id ?? ""} placeholder="name@bank" />
          <Field name="upi_payee_name" label="Payee name" defaultValue={data.upi_payee_name ?? ""} />
        </section>
        <section className="grid gap-4 rounded-3xl border bg-card p-6 shadow-sm md:grid-cols-2">
          <h2 className="font-heading text-2xl md:col-span-2">Bank transfer</h2>
          {BANK_FIELDS.map(([key, label]) => (
            <Field key={key} name={key} label={label} defaultValue={data.bank?.[key] ?? ""} />
          ))}
        </section>
        <Button type="submit" disabled={save.isPending}>
          Save payment settings
        </Button>
      </form>
    </div>
  );
}
