import { ApiError, apiBlob, saveBlob } from "@/lib/api";

export type CounterPerson = {
  participant_id: string;
  attendee_id: string;
  attendee_code: string;
  name: string;
  company: string | null;
  email: string | null;
  phone: string | null;
  role: string;
  has_photo: boolean;
  ticket_id: string | null;
  ticket_code: string | null;
  checked_in_at: string | null;
  check_in_id: string | null;
  badges_printed: number;
};

export type CounterRegistration = {
  id: string;
  registration_code: string;
  status: string;
  payment_status: string;
  total_amount: string;
  currency: string;
  package_name: string | null;
  awaiting_verification: boolean;
  participants: CounterPerson[];
};

export type ScanResult = {
  id: string;
  result:
    | "granted"
    | "already_used"
    | "revoked"
    | "not_eligible"
    | "invalid"
    | "outside_time"
    | "capacity_full"
    | "not_verified";
  denial_reason: string | null;
  station: string;
  scanned_at: string;
  attendee_id: string | null;
  attendee_name: string | null;
  company: string | null;
  package_name: string | null;
  ticket_code: string | null;
  checked_in_at: string | null;
  has_photo: boolean;
  // Only present for scans at an access point.
  access_point_name?: string | null;
  remaining_uses?: number | null;
  reversed?: boolean;
};

export const RESULT_LABELS: Record<ScanResult["result"], string> = {
  granted: "Access granted",
  already_used: "Already used",
  revoked: "Ticket revoked",
  not_eligible: "Not eligible",
  invalid: "Invalid ticket",
  outside_time: "Outside allowed time",
  capacity_full: "Limit reached",
  not_verified: "Not verified (offline)",
};

/** Only a real 403 means "no access"; anything else is a failed request. */
export function loadError(error: unknown, subject: string): string {
  if (error instanceof ApiError && error.status === 403) return `You do not have access to ${subject}.`;
  if (error instanceof ApiError && error.status === 401) return "Your session has ended. Log in again.";
  return `Could not load ${subject}. Check the connection and reload.`;
}

export function clock(value: string): string {
  return new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

/** Print badges through a hidden frame; falls back to a download if the browser refuses. */
export async function printBadges(eventId: string, ticketIds: string[]): Promise<void> {
  const blob = await apiBlob(`/api/v1/events/${eventId}/badges/print`, {
    method: "POST",
    body: JSON.stringify({ ticket_ids: ticketIds }),
  });
  const url = URL.createObjectURL(blob);
  const frame = document.createElement("iframe");
  frame.style.cssText = "position:fixed;width:0;height:0;border:0";
  frame.src = url;
  frame.onload = () => {
    try {
      frame.contentWindow!.focus();
      frame.contentWindow!.print();
    } catch {
      saveBlob(blob, "badges.pdf");
    }
  };
  document.body.appendChild(frame);
  setTimeout(() => {
    frame.remove();
    URL.revokeObjectURL(url);
  }, 60_000);
}
