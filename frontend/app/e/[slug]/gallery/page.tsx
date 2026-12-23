import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { API_URL, type Album, type Photo } from "@/lib/program";

type PublicGallery = { event: { title: string; slug: string }; albums: (Album & { photos: Photo[] })[] };

export const metadata: Metadata = { title: "Event photos" };

export default async function PublicGalleryPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const response = await fetch(`${API_URL}/api/v1/public/events/${slug}/gallery`, { cache: "no-store" });
  if (response.status === 404) notFound();
  if (!response.ok) throw new Error("Unable to load the gallery");
  const data = (await response.json()) as PublicGallery;
  const albums = data.albums.filter((album) => album.photos.length || album.videos.length);

  return (
    <main className="min-h-screen bg-muted/40 px-6 py-12 md:px-16">
      <div className="mx-auto max-w-5xl space-y-8">
        <a href={`/e/${data.event.slug}`} className="text-sm underline">
          Back to {data.event.title}
        </a>
        <h1 className="font-heading text-4xl">Photos</h1>
        {albums.length === 0 ? <p className="text-muted-foreground">No photos have been published yet.</p> : null}
        {albums.map((album) => (
          <section key={album.id} className="space-y-3">
            <h2 className="font-heading text-2xl">{album.name}</h2>
            {album.videos.map((video) => (
              <a key={video.url} href={video.url} target="_blank" rel="noreferrer" className="block underline">
                {video.title}
              </a>
            ))}
            <div className="grid gap-3 sm:grid-cols-3">
              {album.photos.map((photo) => (
                <figure key={photo.id} className="space-y-1">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={`${API_URL}/api/v1/public/events/${slug}/photos/${photo.id}`}
                    alt={photo.caption ?? "Event photo"}
                    className="aspect-square w-full rounded-2xl object-cover"
                  />
                  {album.allow_download ? (
                    <a
                      href={`${API_URL}/api/v1/public/events/${slug}/photos/${photo.id}?size=full`}
                      target="_blank"
                      rel="noreferrer"
                      className="text-xs underline"
                    >
                      Full size
                    </a>
                  ) : null}
                </figure>
              ))}
            </div>
          </section>
        ))}
      </div>
    </main>
  );
}
