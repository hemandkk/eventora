"use client";

import { useCallback, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { saveBlob } from "@/lib/api";
import { publicBlob, publicJson } from "@/lib/payments";
import type { Album, Photo, Question } from "@/lib/program";

type Person = {
  participant_id: string;
  name: string;
  certificate_available: boolean;
  certificate_note: string | null;
  face_enrolled: boolean;
  face_expires_at: string | null;
  matches: (Photo & { allow_download: boolean })[];
  answered_forms: string[];
};

type Experience = {
  confirmed: boolean;
  face_matching: boolean;
  retention_days: number;
  people: Person[];
  albums: (Album & { photos: Photo[] })[];
  forms: { id: string; title: string; questions: Question[] }[];
};

const box = "space-y-4 rounded-3xl border bg-card p-6 shadow-sm";

/** Photos need the registration token, so they are fetched rather than linked. */
function PrivatePhoto({ id, token, photo, download }: { id: string; token: string; photo: Photo; download: boolean }) {
  const [url, setUrl] = useState<string | null>(null);

  useEffect(() => {
    let created: string | null = null;
    let gone = false;
    publicBlob(id, token, `/photos/${photo.id}`)
      .then((blob) => {
        if (gone) return;
        created = URL.createObjectURL(blob);
        setUrl(created);
      })
      .catch(() => {});
    return () => {
      gone = true;
      if (created) URL.revokeObjectURL(created);
    };
  }, [id, token, photo.id]);

  return (
    <figure className="space-y-1">
      {url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={url} alt={photo.caption ?? "Event photo"} className="aspect-square w-full rounded-2xl object-cover" />
      ) : (
        <div className="aspect-square w-full rounded-2xl bg-muted" />
      )}
      {download ? (
        <button
          type="button"
          className="text-xs underline"
          onClick={async () => saveBlob(await publicBlob(id, token, `/photos/${photo.id}?size=full`), `${photo.id}.jpg`)}
        >
          Download
        </button>
      ) : null}
    </figure>
  );
}

export function AttendeeExperience({ id, token }: { id: string; token: string }) {
  const [data, setData] = useState<Experience | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setData(await publicJson<Experience>(id, token, "/experience"));
  }, [id, token]);

  useEffect(() => {
    publicJson<Experience>(id, token, "/experience")
      .then(setData)
      .catch(() => setNotice("Photos, certificates and feedback could not be loaded."));
  }, [id, token]);

  async function run(action: () => Promise<unknown>, done?: string) {
    setBusy(true);
    setNotice(null);
    try {
      await action();
      await load();
      if (done) setNotice(done);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  const message = notice ? (
    <p role="status" className="text-sm font-medium">
      {notice}
    </p>
  ) : null;
  if (!data) return message;
  if (!data.confirmed) return null;
  const certificates = data.people.filter((person) => person.certificate_available);
  const albums = data.albums.filter((album) => album.photos.length || album.videos.length);

  return (
    <div className="space-y-6">
      {message}
      {certificates.length ? (
        <section className={box}>
          <h2 className="font-heading text-2xl">Certificates</h2>
          {certificates.map((person) => (
            <Button
              key={person.participant_id}
              variant="outline"
              disabled={busy}
              onClick={() =>
                run(async () =>
                  saveBlob(
                    await publicBlob(id, token, `/certificates/${person.participant_id}`),
                    `certificate-${person.name}.pdf`,
                  ),
                )
              }
            >
              Download certificate for {person.name}
            </Button>
          ))}
        </section>
      ) : null}

      {data.face_matching ? (
        <section className={box}>
          <h2 className="font-heading text-2xl">Find my photos</h2>
          <p className="text-sm text-muted-foreground">
            Optional. Upload a selfie to find event photos you appear in. We keep a face template, not the selfie, and
            delete it {data.retention_days} days after the event or as soon as you withdraw. It is never used to admit
            or refuse anyone.
          </p>
          {data.people.map((person) => (
            <div key={person.participant_id} className="space-y-3 rounded-2xl border p-4">
              <p className="font-medium">{person.name}</p>
              {person.face_enrolled ? (
                <>
                  {person.matches.length ? (
                    <div className="grid grid-cols-3 gap-3">
                      {person.matches.map((photo) => (
                        <PrivatePhoto key={photo.id} id={id} token={token} photo={photo} download={photo.allow_download} />
                      ))}
                    </div>
                  ) : (
                    <p className="text-sm text-muted-foreground">No matching photos yet. Check again later.</p>
                  )}
                  <Button
                    variant="ghost"
                    disabled={busy}
                    onClick={() =>
                      run(
                        () => publicJson(id, token, `/face/${person.participant_id}`, { method: "DELETE" }),
                        "Consent withdrawn and face data deleted.",
                      )
                    }
                  >
                    Withdraw consent and delete my face data
                  </Button>
                </>
              ) : (
                <form
                  className="space-y-2 text-sm"
                  onSubmit={(event) => {
                    event.preventDefault();
                    const form = new FormData(event.currentTarget);
                    form.set("participant_id", person.participant_id);
                    form.set("confirmed", "true");
                    run(() => publicJson(id, token, "/face", { method: "POST", body: form }), "You are opted in.");
                  }}
                >
                  <input name="file" type="file" accept="image/png,image/jpeg,image/webp" required aria-label="Selfie" />
                  <label className="flex items-start gap-2">
                    <input type="checkbox" required className="mt-1" />
                    <span>
                      I am {person.name}, or their parent or guardian, and I consent to matching this face against event
                      photos.
                    </span>
                  </label>
                  <Button type="submit" variant="outline" disabled={busy}>
                    Opt in
                  </Button>
                </form>
              )}
            </div>
          ))}
        </section>
      ) : null}

      {albums.length ? (
        <section className={box}>
          <h2 className="font-heading text-2xl">Gallery</h2>
          {albums.map((album) => (
            <div key={album.id} className="space-y-2">
              <p className="font-medium">{album.name}</p>
              {album.videos.map((video) => (
                <a key={video.url} href={video.url} target="_blank" rel="noreferrer" className="block text-sm underline">
                  {video.title}
                </a>
              ))}
              <div className="grid grid-cols-3 gap-3">
                {album.photos.map((photo) => (
                  <PrivatePhoto key={photo.id} id={id} token={token} photo={photo} download={album.allow_download} />
                ))}
              </div>
            </div>
          ))}
        </section>
      ) : null}

      {data.forms.map((form) => (
        <form
          key={form.id}
          className={box}
          onSubmit={(event) => {
            event.preventDefault();
            const values = new FormData(event.currentTarget);
            const answers: Record<string, string | number> = {};
            for (const question of form.questions) {
              const value = String(values.get(question.id) ?? "");
              if (value) answers[question.id] = question.type === "rating" ? Number(value) : value;
            }
            run(
              () =>
                publicJson(id, token, `/feedback/${form.id}`, {
                  method: "POST",
                  body: JSON.stringify({ participant_id: values.get("participant_id"), answers }),
                }),
              "Thank you for your feedback.",
            );
          }}
        >
          <h2 className="font-heading text-2xl">{form.title}</h2>
          <label className="block space-y-1 text-sm">
            <span className="font-medium">From</span>
            <select name="participant_id" className="h-9 w-full rounded-lg border bg-background px-3">
              {data.people.map((person) => (
                <option key={person.participant_id} value={person.participant_id}>
                  {person.name}
                  {person.answered_forms.includes(form.id) ? " (answered, sending again replaces it)" : ""}
                </option>
              ))}
            </select>
          </label>
          {form.questions.map((question) => (
            <fieldset key={question.id} className="space-y-2 text-sm">
              <legend className="font-medium">
                {question.label}
                {question.required ? " *" : ""}
              </legend>
              {question.type === "text" ? (
                <Textarea name={question.id} required={question.required} maxLength={2000} aria-label={question.label} />
              ) : (
                <div className="flex flex-wrap gap-4">
                  {(question.type === "rating" ? ["1", "2", "3", "4", "5"] : question.options).map((option) => (
                    <label key={option} className="flex items-center gap-1">
                      <input type="radio" name={question.id} value={option} required={question.required} />
                      {option}
                    </label>
                  ))}
                </div>
              )}
            </fieldset>
          ))}
          <Button type="submit" disabled={busy}>
            Send feedback
          </Button>
        </form>
      ))}
    </div>
  );
}
