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
  starts_at: string | null;
  ends_at: string | null;
  venue: string | null;
  location: string | null;
  category: string | null;
  event_type: string | null;
  published_at: string | null;
  public_path: string | null;
  admin_invitation_token?: string | null;
};

export type ThemeItem = {
  id: string;
  code: string;
  name: string;
  description: string | null;
  layout: Record<string, string>;
  scope: string;
};

export type EventBranding = {
  event_id: string;
  theme_id: string | null;
  theme_code: string | null;
  primary_color: string;
  secondary_color: string;
  accent_color: string;
  background_color: string;
  text_color: string;
  heading_font: string;
  body_font: string;
  logo_url: string | null;
  banner_url: string | null;
  thumbnail_url: string | null;
  favicon_url: string | null;
};

export type EventSettings = {
  event_id: string;
  registration_open: boolean;
  approval_required: boolean;
  contact_email: string | null;
  contact_phone: string | null;
  config: Record<string, unknown>;
};

export type MicrositeSection = {
  id: string;
  section_type: string;
  sort_order: number;
  content: Record<string, unknown>;
  is_visible: boolean;
};

export type MicrositePage = {
  id: string;
  slug: string;
  title: string;
  status: string;
  sort_order: number;
  seo_title: string | null;
  seo_description: string | null;
  seo_image_url: string | null;
  canonical_url: string | null;
  robots_index: boolean;
  sections: MicrositeSection[];
};

export type PublicMicrosite = {
  event: {
    title: string;
    slug: string;
    timezone: string;
    starts_at: string | null;
    ends_at: string | null;
    venue: string | null;
    location: string | null;
    description: string | null;
    visibility: string;
    public_path: string;
  };
  branding: EventBranding;
  page: MicrositePage;
  pages: { slug: string; title: string }[];
  seo: {
    title: string;
    description: string | null;
    image_url: string | null;
    canonical_url: string;
    robots_index: boolean;
  };
};
