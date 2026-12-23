import { publicImage, when, type PublicProgram, type Sponsor } from "@/lib/program";

export const PROGRAM_SECTIONS = ["speakers", "agenda", "sponsors", "partners", "gallery"];

const cardClass = "rounded-2xl border bg-white/50 p-5";

function Logos({ slug, items }: { slug: string; items: Sponsor[] }) {
  return (
    <div className="mt-8 grid gap-4 md:grid-cols-3">
      {items.map((item) => {
        const inner = (
          <>
            {item.has_image ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={publicImage(slug, "sponsors", item)} alt="" className="mb-3 h-16 object-contain" />
            ) : null}
            <p className="font-heading text-xl">{item.name}</p>
            {item.category ? <p className="text-sm opacity-70">{item.category}</p> : null}
          </>
        );
        return item.website ? (
          <a key={item.id} href={item.website} target="_blank" rel="noreferrer" className={cardClass}>
            {inner}
          </a>
        ) : (
          <article key={item.id} className={cardClass}>
            {inner}
          </article>
        );
      })}
    </div>
  );
}

/** Live entries for a microsite section, or null so its hand-written content shows. */
export function programContent(type: string, program: PublicProgram | undefined, slug: string, timeZone: string) {
  if (!program) return null;
  if (type === "gallery") {
    return (
      <a href={`/e/${slug}/gallery`} className="mt-4 inline-block underline">
        See the event photos
      </a>
    );
  }
  if (type === "speakers" && program.speakers.length) {
    return (
      <div className="mt-8 grid gap-4 md:grid-cols-3">
        {program.speakers.map((speaker) => (
          <article key={speaker.id} className={cardClass}>
            {speaker.has_image ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={publicImage(slug, "speakers", speaker)} alt="" className="mb-3 size-20 rounded-full object-cover" />
            ) : null}
            <h3 className="font-heading text-xl">{speaker.name}</h3>
            <p className="text-sm opacity-70">
              {[speaker.designation, speaker.organization].filter(Boolean).join(", ")}
            </p>
            {speaker.bio ? <p className="mt-2 text-sm leading-6">{speaker.bio}</p> : null}
            {speaker.links.map((link) => (
              <a key={link.url} href={link.url} target="_blank" rel="noreferrer" className="mt-2 block text-sm underline">
                {link.label}
              </a>
            ))}
          </article>
        ))}
      </div>
    );
  }
  if (type === "agenda" && program.sessions.length) {
    return (
      <ol className="mt-8 max-w-3xl space-y-3">
        {program.sessions.map((session) => (
          <li key={session.id} className={cardClass}>
            <p className="text-sm opacity-70">
              {when(session.starts_at, timeZone)}
              {session.hall ? ` · ${session.hall}` : ""}
            </p>
            <h3 className="font-heading text-xl">{session.title}</h3>
            {session.speakers.length ? (
              <p className="text-sm">{session.speakers.map((item) => item.name).join(", ")}</p>
            ) : null}
            {session.description ? <p className="mt-2 text-sm leading-6">{session.description}</p> : null}
          </li>
        ))}
      </ol>
    );
  }
  if (type === "sponsors" && (program.sponsors.length || program.exhibitors.length)) {
    return (
      <>
        <Logos slug={slug} items={program.sponsors} />
        {program.exhibitors.length ? (
          <>
            <h3 className="mt-10 font-heading text-2xl">Exhibitors</h3>
            <div className="mt-4 grid gap-4 md:grid-cols-3">
              {program.exhibitors.map((item) => (
                <article key={item.id} className={cardClass}>
                  {item.has_image ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={publicImage(slug, "exhibitors", item)} alt="" className="mb-3 h-16 object-contain" />
                  ) : null}
                  <p className="font-heading text-xl">{item.name}</p>
                  {item.booth ? <p className="text-sm opacity-70">Booth {item.booth}</p> : null}
                  {item.description ? <p className="mt-2 text-sm leading-6">{item.description}</p> : null}
                </article>
              ))}
            </div>
          </>
        ) : null}
      </>
    );
  }
  if (type === "partners" && program.partners.length) return <Logos slug={slug} items={program.partners} />;
  return null;
}
