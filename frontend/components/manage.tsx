"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, apiForm, ApiError } from "@/lib/api";

export const card = "rounded-3xl border bg-card p-6 shadow-sm";

/** One mutation for every write on a management page: send, report errors, refresh. */
export function useSave(queryKey: unknown[]) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ path, method = "POST", body }: { path: string; method?: string; body?: unknown }) =>
      body instanceof FormData
        ? apiForm(path, body, {}, method)
        : api(path, { method, body: body === undefined ? undefined : JSON.stringify(body) }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey }),
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Something went wrong"),
  });
}

export function PageTitle({ kicker, title, children }: { kicker: string; title: string; children: React.ReactNode }) {
  return (
    <div>
      <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">{kicker}</p>
      <h1 className="mt-2 font-heading text-4xl">{title}</h1>
      <p className="mt-2 text-muted-foreground">{children}</p>
    </div>
  );
}

export function Field({ label, wide, children }: { label: string; wide?: boolean; children: React.ReactNode }) {
  return (
    <label className={`space-y-1 text-sm ${wide ? "md:col-span-2" : ""}`}>
      <span className="block font-medium">{label}</span>
      {children}
    </label>
  );
}

export function Check({ name, label, defaultChecked }: { name: string; label: string; defaultChecked?: boolean }) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <input type="checkbox" name={name} defaultChecked={defaultChecked} />
      {label}
    </label>
  );
}

export function ImagePicker({ label, onPick }: { label: string; onPick: (form: FormData) => void }) {
  return (
    <label className="cursor-pointer text-sm underline">
      {label}
      <input
        type="file"
        accept="image/png,image/jpeg,image/webp"
        className="sr-only"
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (!file) return;
          const form = new FormData();
          form.append("file", file);
          onPick(form);
          event.target.value = "";
        }}
      />
    </label>
  );
}
