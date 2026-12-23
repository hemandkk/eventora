const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type PaymentRow = {
  id: string;
  registration_id: string;
  registration_code: string;
  registration_status: string;
  payer_name: string;
  amount: string;
  currency: string;
  method: string;
  status: string;
  verification_status: string;
  provider_payment_id: string | null;
  external_reference: string | null;
  rejection_reason: string | null;
  reconciled_at: string | null;
  refunded_amount: string;
  receipts: { id: string; file_name: string }[];
  created_at: string;
};

export type PaymentOverview = {
  payments: PaymentRow[];
  totals: { currency: string; collected: string; refunded: string; net: string }[];
  awaiting_verification: number;
  unreconciled: number;
  issues: { payment_id: string; message: string }[];
};

export type TicketRow = {
  id: string;
  ticket_code: string;
  status: string;
  attendee_name: string;
  registration_id: string;
  registration_code: string;
  package_name: string | null;
  template_version_number: number;
};

export type LayoutElement = {
  type: "text" | "qr" | "image" | "shape" | "photo";
  x: number;
  y: number;
  w: number;
  h: number;
  content?: string;
  font_size?: number;
  color?: string;
  align?: "left" | "center" | "right";
  radius?: number;
  src?: string | null;
};

export type TicketLayout = {
  width: number;
  height: number;
  background: string;
  elements: LayoutElement[];
};

export type TicketTemplate = {
  id: string;
  name: string;
  category: string;
  is_default: boolean;
  version_number: number;
  layout: TicketLayout;
};

export type PublicRegistrationSummary = {
  id: string;
  registration_code: string;
  status: string;
  payment_status: string;
  total_amount: string;
  currency: string;
  package_name: string;
  event: { title: string; slug: string };
  checkout: {
    methods: string[];
    instructions: string | null;
    upi: { upi_id: string; uri: string; qr: string } | null;
    bank: Record<string, string> | null;
  } | null;
  payments: {
    id: string;
    amount: string;
    method: string;
    status: string;
    rejection_reason: string | null;
    receipts: { id: string; file_name: string }[];
  }[];
  tickets: { id: string; ticket_code: string; attendee_name: string }[];
};

export const METHOD_LABELS: Record<string, string> = {
  razorpay: "Pay online (Razorpay)",
  upi: "UPI",
  bank_transfer: "Bank transfer",
  cash: "Cash at venue",
  manual: "Manual",
};

export function humanize(value: string): string {
  return value.replaceAll("_", " ");
}

async function publicFetch(registrationId: string, token: string, path: string, init: RequestInit = {}) {
  const headers = new Headers(init.headers);
  headers.set("X-Registration-Token", token);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  const response = await fetch(`${API_URL}/api/v1/public/registrations/${registrationId}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.message ?? "Request failed");
  }
  return response;
}

export async function publicJson<T>(registrationId: string, token: string, path = "", init?: RequestInit): Promise<T> {
  return (await publicFetch(registrationId, token, path, init)).json() as Promise<T>;
}

export async function publicBlob(registrationId: string, token: string, path: string): Promise<Blob> {
  return (await publicFetch(registrationId, token, path)).blob();
}
