"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { api, apiForm, apiText, ApiError } from "@/lib/api";
import type { ImportJob, RegistrationPackage } from "@/lib/types";

type Preview = {
  job: ImportJob;
  fields: string[];
  rows: { row_number: number; raw_data: Record<string, string>; status: string; error_messages: string[] }[];
};

export default function ImportsPage() {
  const params = useParams<{ eventId: string }>();
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const jobs = useQuery({
    queryKey: ["imports", params.eventId],
    queryFn: () => api<ImportJob[]>(`/api/v1/events/${params.eventId}/imports`),
  });
  const packages = useQuery({
    queryKey: ["packages", params.eventId],
    queryFn: () => api<RegistrationPackage[]>(`/api/v1/events/${params.eventId}/packages`),
  });
  const preview = useQuery({
    queryKey: ["import-preview", params.eventId, selectedId],
    queryFn: () => api<Preview>(`/api/v1/events/${params.eventId}/imports/${selectedId}`),
    enabled: Boolean(selectedId),
  });
  const upload = useMutation({
    mutationFn: (file: File) => {
      const body = new FormData();
      body.append("file", file);
      return apiForm<ImportJob>(`/api/v1/events/${params.eventId}/imports`, body, {
        "Idempotency-Key": `${file.name}-${file.size}-${file.lastModified}`,
      });
    },
    onSuccess: (job) => {
      queryClient.invalidateQueries({ queryKey: ["imports", params.eventId] });
      setSelectedId(job.id);
      toast.success("File uploaded");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to upload file"),
  });
  const saveMapping = useMutation({
    mutationFn: (payload: { column_mapping: Record<string, string>; package_id: string | null }) =>
      api(`/api/v1/events/${params.eventId}/imports/${selectedId}`, { method: "PATCH", body: JSON.stringify(payload) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["import-preview", params.eventId, selectedId] });
      toast.success("Mapping saved");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to save mapping"),
  });
  const run = useMutation({
    mutationFn: () => api<ImportJob>(`/api/v1/events/${params.eventId}/imports/${selectedId}/run`, { method: "POST" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["imports", params.eventId] });
      queryClient.invalidateQueries({ queryKey: ["import-preview", params.eventId, selectedId] });
      queryClient.invalidateQueries({ queryKey: ["attendees", params.eventId] });
      toast.success("Import finished");
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Unable to run import"),
  });

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Bulk records</p>
        <h1 className="mt-2 font-heading text-4xl">Imports</h1>
        <p className="mt-2 text-muted-foreground">CSV and Excel rows use the same attendee identity rules as online registration.</p>
      </div>
      <div className="rounded-3xl border bg-card p-6 shadow-sm">
        <Label htmlFor="import-file">Upload CSV or XLSX</Label>
        <input
          id="import-file"
          className="mt-3 block"
          type="file"
          accept=".csv,.xlsx"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) upload.mutate(file);
          }}
        />
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        {jobs.data?.map((job) => (
          <button key={job.id} type="button" className="text-left" onClick={() => setSelectedId(job.id)}>
            <Card>
              <CardHeader className="flex flex-row items-center justify-between">
                <CardTitle>{job.file_name}</CardTitle>
                <Badge>{job.status}</Badge>
              </CardHeader>
              <CardContent className="text-sm text-muted-foreground">
                {job.success_count} imported · {job.failure_count} failed · {job.duplicate_count} reused identities
              </CardContent>
            </Card>
          </button>
        ))}
      </div>
      {preview.data ? (
        <div className="space-y-4 rounded-3xl border bg-card p-6 shadow-sm">
          <h2 className="font-heading text-2xl">Column mapping</h2>
          <div className="space-y-2">
            <Label htmlFor="import-package">Package</Label>
            <select
              id="import-package"
              className="h-9 w-full rounded-lg border bg-background px-3 text-sm"
              defaultValue={preview.data.job.package_id ?? ""}
              onChange={(event) =>
                saveMapping.mutate({
                  column_mapping: preview.data?.job.column_mapping ?? {},
                  package_id: event.target.value || null,
                })
              }
            >
              {packages.data?.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </div>
          {preview.data.fields.map((field) => (
            <div key={field} className="grid gap-2 md:grid-cols-[180px_1fr] md:items-center">
              <Label>{field}</Label>
              <select
                className="h-9 w-full rounded-lg border bg-background px-3 text-sm"
                value={preview.data.job.column_mapping[field] ?? ""}
                onChange={(event) =>
                  saveMapping.mutate({
                    column_mapping: { ...preview.data!.job.column_mapping, [field]: event.target.value },
                    package_id: preview.data!.job.package_id,
                  })
                }
              >
                <option value="">Not mapped</option>
                {preview.data.job.headers.map((header) => (
                  <option key={header} value={header}>
                    {header}
                  </option>
                ))}
              </select>
            </div>
          ))}
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => run.mutate()} disabled={run.isPending}>
              Run import
            </Button>
            <Button
              variant="outline"
              onClick={async () => {
                const csv = await apiText(`/api/v1/events/${params.eventId}/imports/${selectedId}/invalid`);
                const blob = new Blob([csv], { type: "text/csv" });
                const url = URL.createObjectURL(blob);
                const link = document.createElement("a");
                link.href = url;
                link.download = "invalid-rows.csv";
                link.click();
                URL.revokeObjectURL(url);
              }}
            >
              Download invalid rows
            </Button>
          </div>
          <div className="space-y-2 text-sm">
            {preview.data.rows.map((row) => (
              <p key={row.row_number}>
                Row {row.row_number}: {row.status}
                {row.error_messages.length ? ` · ${row.error_messages.join("; ")}` : ""}
              </p>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}
