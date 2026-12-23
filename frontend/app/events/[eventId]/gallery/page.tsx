"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { card, Check, Field, PageTitle, useSave } from "@/components/manage";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { selectClass } from "@/lib/access";
import { api, apiForm } from "@/lib/api";
import { loadError } from "@/lib/onsite";
import { API_URL, type Album, type Photo } from "@/lib/program";

type Gallery = {
  albums: Album[];
  can_manage: boolean;
  can_upload: boolean;
  face_matching: { enabled: boolean; retention_days: number; available: boolean };
};

const VISIBILITY = { draft: "Team only", attendees: "Registered attendees", public: "Public" };

function AlbumForm({ album, onSave }: { album?: Album; onSave: (body: unknown) => Promise<unknown> }) {
  return (
    <form
      className="grid gap-3 md:grid-cols-2"
      onSubmit={async (event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const data = new FormData(form);
        const video = String(data.get("video") ?? "").trim();
        await onSave({
          name: data.get("name"),
          description: album?.description ?? null,
          visibility: data.get("visibility"),
          allow_download: data.has("allow_download"),
          videos: video ? [{ title: "Watch the video", url: video }] : [],
        });
        if (!album) form.reset();
      }}
    >
      <Field label="Album name">
        <Input name="name" required maxLength={120} defaultValue={album?.name} />
      </Field>
      <Field label="Who can see it">
        <select name="visibility" className={selectClass} defaultValue={album?.visibility ?? "draft"}>
          {Object.entries(VISIBILITY).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Video link (optional)" wide>
        <Input name="video" type="url" defaultValue={album?.videos[0]?.url ?? ""} />
      </Field>
      <Check name="allow_download" label="Attendees may download full photos" defaultChecked={album?.allow_download} />
      <div className="md:col-span-2">
        <Button type="submit">{album ? "Save album" : "Add album"}</Button>
      </div>
    </form>
  );
}

export default function GalleryPage() {
  const { eventId } = useParams<{ eventId: string }>();
  const base = `/api/v1/events/${eventId}`;
  const [open, setOpen] = useState<string | null>(null);
  const [progress, setProgress] = useState<string | null>(null);
  const query = useQuery({ queryKey: ["gallery", eventId], queryFn: () => api<Gallery>(`${base}/albums`) });
  const photos = useQuery({
    queryKey: ["gallery", eventId, open],
    queryFn: () => api<Photo[]>(`${base}/albums/${open}/photos`),
    enabled: Boolean(open),
  });
  const save = useSave(["gallery", eventId]);

  if (query.isLoading) return <p>Loading gallery...</p>;
  if (!query.data) return <p className="text-destructive">{loadError(query.error, "the photo gallery")}</p>;
  const { albums, can_manage: canManage, can_upload: canUpload, face_matching: face } = query.data;
  const album = albums.find((item) => item.id === open);

  // One request per file, so one bad photo does not lose the rest of the batch.
  async function upload(files: File[]) {
    const failed: string[] = [];
    for (const [index, file] of files.entries()) {
      setProgress(`Uploading ${index + 1} of ${files.length}...`);
      const form = new FormData();
      form.append("file", file);
      try {
        await apiForm(`${base}/albums/${open}/photos`, form);
      } catch (error) {
        failed.push(`${file.name}: ${error instanceof Error ? error.message : "failed"}`);
      }
    }
    setProgress(null);
    if (failed.length) toast.error(failed.join("\n"));
    await Promise.all([query.refetch(), photos.refetch()]);
  }

  return (
    <div className="space-y-8">
      <PageTitle kicker="Media" title="Photo gallery">
        Photographers added under Team can upload to any album. Public albums appear on the event website.
      </PageTitle>

      {canManage ? (
        <form
          key={`${face.enabled}-${face.retention_days}`}
          className={`${card} space-y-3`}
          onSubmit={(event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            const enabled = data.has("enabled");
            if (face.enabled && !enabled && !window.confirm("This erases every attendee's face data. Continue?")) return;
            save.mutate(
              {
                path: `${base}/face-matching`,
                method: "PUT",
                body: { enabled, retention_days: Number(data.get("retention_days")) },
              },
              { onSuccess: () => toast.success("Face matching settings saved") },
            );
          }}
        >
          <h2 className="font-heading text-2xl">Find my photos</h2>
          <p className="text-sm text-muted-foreground">
            Attendees can opt in from their registration page with a selfie. Matching runs on this server, and no face
            data is kept for anyone who has not opted in.
          </p>
          {face.available ? null : (
            <p className="text-sm text-destructive">The face models are not installed on this server.</p>
          )}
          <Check name="enabled" label="Offer face matching to attendees" defaultChecked={face.enabled} />
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Delete face data this many days after the event">
              <Input name="retention_days" type="number" min={1} max={365} defaultValue={face.retention_days} />
            </Field>
            <Button type="submit" variant="outline">
              Save
            </Button>
          </div>
        </form>
      ) : null}

      <div className="space-y-3">
        {albums.length === 0 ? <p className="text-muted-foreground">No albums yet.</p> : null}
        {albums.map((item) => (
          <div key={item.id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border bg-card p-4">
            <p className="font-medium">
              {item.name} <Badge variant="secondary">{VISIBILITY[item.visibility]}</Badge>{" "}
              <span className="text-sm font-normal text-muted-foreground">{item.photo_count} photos</span>
            </p>
            <Button variant="outline" size="sm" onClick={() => setOpen(open === item.id ? null : item.id)}>
              {open === item.id ? "Close" : "Open"}
            </Button>
          </div>
        ))}
      </div>

      {album ? (
        <section className={`${card} space-y-4`}>
          <h2 className="font-heading text-2xl">{album.name}</h2>
          {canUpload ? (
            <Field label="Add photos (JPEG, PNG or WebP, up to 10 MB each)">
              <Input
                id="photos"
                type="file"
                multiple
                accept="image/png,image/jpeg,image/webp"
                disabled={Boolean(progress)}
                onChange={(event) => {
                  const files = Array.from(event.target.files ?? []);
                  event.target.value = "";
                  if (files.length) upload(files);
                }}
              />
            </Field>
          ) : null}
          {progress ? <p className="text-sm">{progress}</p> : null}
          <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-4">
            {photos.data?.map((photo) => (
              <figure key={photo.id} className="space-y-1">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={`${API_URL}${base}/photos/${photo.id}`}
                  alt={photo.caption ?? "Event photo"}
                  className="aspect-square w-full rounded-2xl object-cover"
                />
                {canManage || photo.mine ? (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => save.mutate({ path: `${base}/photos/${photo.id}`, method: "DELETE" })}
                  >
                    Delete
                  </Button>
                ) : null}
              </figure>
            ))}
          </div>
          {canManage ? (
            <div className="space-y-3 border-t pt-4">
              <AlbumForm
                key={album.id}
                album={album}
                onSave={(body) => save.mutateAsync({ path: `${base}/albums/${album.id}`, method: "PUT", body })}
              />
              <Button
                variant="ghost"
                onClick={() => {
                  if (window.confirm(`Delete ${album.name} and all its photos?`)) {
                    save.mutate({ path: `${base}/albums/${album.id}`, method: "DELETE" });
                    setOpen(null);
                  }
                }}
              >
                Delete album
              </Button>
            </div>
          ) : null}
        </section>
      ) : null}

      {canManage ? (
        <div className={card}>
          <AlbumForm onSave={(body) => save.mutateAsync({ path: `${base}/albums`, body })} />
        </div>
      ) : null}
    </div>
  );
}
