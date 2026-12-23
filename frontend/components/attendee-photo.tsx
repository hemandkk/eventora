"use client";

import { useEffect, useState } from "react";
import { apiBlob } from "@/lib/api";

/** Photos need the session cookie, so they are fetched rather than linked. */
export function AttendeePhoto({
  eventId,
  attendeeId,
  version = 0,
  className,
  load,
}: {
  eventId?: string;
  attendeeId: string;
  version?: number;
  className?: string;
  /** Overrides how the image is fetched, for devices that have no session cookie. */
  load?: (attendeeId: string) => Promise<Blob>;
}) {
  const [url, setUrl] = useState<string | null>(null);

  useEffect(() => {
    let objectUrl: string | null = null;
    let cancelled = false;
    (load ? load(attendeeId) : apiBlob(`/api/v1/events/${eventId}/onsite/attendees/${attendeeId}/photo`))
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      setUrl(null);
    };
  }, [eventId, attendeeId, version, load]);

  // eslint-disable-next-line @next/next/no-img-element
  return url ? <img src={url} alt="Attendee" className={className} /> : null;
}
