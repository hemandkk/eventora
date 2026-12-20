export type User = {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  email_verified_at: string | null;
  mfa_enabled: boolean;
  is_active: boolean;
};

export type Workspace = {
  type: "platform" | "organization" | "event";
  id: string;
  name: string;
  href: string;
  organization_id?: string;
};

export type Organization = {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  contact_name: string | null;
  email: string | null;
  phone: string | null;
  address: string | null;
  country: string | null;
  website: string | null;
  tax_info: string | null;
  status: string;
  created_at: string;
};

export type Member = {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  status: string;
  roles: string[];
};

export type EventItem = {
  id: string;
  organization_id: string;
  title: string;
  slug: string;
  timezone: string;
  status: string;
  visibility: string;
  description: string | null;
};
