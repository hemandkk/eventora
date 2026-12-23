export type AccessPoint = {
  id: string;
  name: string;
  kind: string;
  location: string | null;
  opens_at: string | null;
  closes_at: string | null;
  capacity: number | null;
  status: "active" | "inactive";
  rules: { package_id: string; uses: number }[];
  counters: { id: string; name: string; status: "active" | "inactive" }[];
};

export type AccessPointList = { access_points: AccessPoint[]; can_configure: boolean };

export const KIND_LABELS: Record<string, string> = {
  meal: "Meal",
  entrance: "Entrance",
  vip: "VIP area",
  workshop: "Workshop",
  session: "Session",
  exhibition: "Exhibition",
  restricted: "Restricted area",
};

export const selectClass = "h-9 w-full rounded-lg border bg-background px-3 text-sm";
