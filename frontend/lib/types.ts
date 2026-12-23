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

export type Attendee = {
  id: string;
  event_id: string;
  attendee_code: string;
  status: string;
  merged_into_attendee_id: string | null;
  full_name: string;
  email: string | null;
  phone: string | null;
  company: string | null;
  designation: string | null;
  country: string | null;
  photo_key: string | null;
  custom_attributes: Record<string, unknown>;
  created_at: string;
};

export type AttendeeDetail = Attendee & {
  notes: { id: string; body: string; created_by: string | null; created_at: string }[];
  consents: {
    consent_type: string;
    granted: boolean;
    granted_at: string | null;
    withdrawn_at: string | null;
    source: string | null;
    policy_version: string | null;
  }[];
  registrations: { id: string; registration_code: string; status: string; role: string }[];
  form_responses: { id: string; answers: Record<string, unknown> }[];
};

export type AttendeeMatch = {
  id: string;
  left_attendee_id: string;
  right_attendee_id: string;
  signals: Record<string, boolean>;
  score: number;
  status: string;
  left_name: string | null;
  right_name: string | null;
};

export type RegistrationPackage = {
  id: string;
  event_id: string;
  name: string;
  package_type: string;
  price: string | number;
  currency: string;
  quantity: number | null;
  sold_count: number;
  ticket_template_id: string | null;
  companion_limit: number;
  min_group_size: number;
  max_group_size: number;
  visibility: string;
  status: string;
  entitlements: string[];
};

export type FormField = {
  id?: string;
  field_key: string;
  field_type: string;
  label: string;
  required: boolean;
  validation: Record<string, unknown>;
  conditions: Record<string, unknown>;
  options: string[];
  sort_order: number;
  package_id: string | null;
  applies_to: string;
};

export type RegistrationForm = {
  id: string;
  event_id: string;
  name: string;
  current_version_id: string | null;
  version_number: number | null;
  published_at: string | null;
  fields: FormField[];
};

export type RegistrationParticipant = {
  id: string;
  role: string;
  attendee: Attendee | null;
};

export type RegistrationRecord = {
  id: string;
  event_id: string;
  registration_code: string;
  package_id: string;
  primary_attendee_id: string;
  registration_type: string;
  status: string;
  payment_status: string;
  form_version_id: string | null;
  total_amount: string | number;
  currency: string;
  created_at: string;
  primary_name: string | null;
  package_name: string | null;
  participants: RegistrationParticipant[];
  access_token?: string | null;
};

export type ImportJob = {
  id: string;
  event_id: string;
  file_name: string;
  status: string;
  package_id: string | null;
  column_mapping: Record<string, string>;
  headers: string[];
  total_rows: number;
  success_count: number;
  failure_count: number;
  skip_count: number;
  duplicate_count: number;
  created_at: string;
  completed_at: string | null;
};

export type PublicRegistrationOptions = {
  event: { title: string; slug: string; public_path: string };
  registration_open: boolean;
  packages: RegistrationPackage[];
  form: RegistrationForm | null;
};

export type PublicMicrosite = {
  program?: import("@/lib/program").PublicProgram;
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
