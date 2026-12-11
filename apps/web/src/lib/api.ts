import type {
  ChecklistItem,
  Comparison,
  DaySwap,
  LearnedFactor,
  TripReview,
  LeaveBy,
  RainPlan,
  Fix,
  FixAll,
  NearbyPlace,
  PlacesResponse,
  PlanDoc,
  PlanRow,
  Rehearsal,
  Sample,
  Badge,
} from "./types";

export interface AddPlace {
  day_index: number;
  name: string;
  lat: number;
  lon: number;
  category: string;
  duration_min: number;
  opening_hours?: string | null;
  entry_fee?: number | null;
  osm_id?: string | null;
}

export interface WhatIfChanges {
  skip: string[];
  shift: Record<number, number>;
  extend: Record<string, number>;
  add?: AddPlace[];
}

export function addFor(p: NearbyPlace, day = p.near.day_index): AddPlace {
  return {
    day_index: day,
    name: p.name,
    lat: p.lat,
    lon: p.lon,
    category: p.category,
    duration_min: p.duration_min,
    opening_hours: p.opening_hours,
    entry_fee: p.entry_fee,
    osm_id: p.osm_id && !p.osm_id.startsWith("Q") ? p.osm_id : null,
  };
}

const TOKENS = "tripmate.editTokens";
const AUTH = "tripmate.auth";

export function editTokens(): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(TOKENS) || "{}");
  } catch {
    return {};
  }
}

export function rememberPlan(id: string, token: string) {
  localStorage.setItem(
    TOKENS,
    JSON.stringify({ ...editTokens(), [id]: token }),
  );
}

export function forgetPlan(id: string) {
  const t = editTokens();
  delete t[id];
  localStorage.setItem(TOKENS, JSON.stringify(t));
}

export function canEdit(id: string) {
  return Boolean(editTokens()[id]) || Boolean(auth());
}

export interface AuthState {
  token: string;
  user: { id: string; email: string; name?: string | null };
}

export function auth(): AuthState | null {
  try {
    return JSON.parse(localStorage.getItem(AUTH) || "null");
  } catch {
    return null;
  }
}

export function setAuth(a: AuthState | null) {
  if (a) localStorage.setItem(AUTH, JSON.stringify(a));
  else localStorage.removeItem(AUTH);
  window.dispatchEvent(new Event("tripmate-auth"));
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(
  path: string,
  init: RequestInit & { planId?: string } = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  const a = auth();
  if (a) headers.set("Authorization", `Bearer ${a.token}`);
  if (init.planId && editTokens()[init.planId])
    headers.set("X-Edit-Token", editTokens()[init.planId]);
  if (init.body && !(init.body instanceof FormData))
    headers.set("Content-Type", "application/json");
  const res = await fetch(path, { ...init, headers });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail =
      typeof data.detail === "string"
        ? data.detail
        : Array.isArray(data.detail)
          ? data.detail[0]?.msg
          : null;
    throw new ApiError(res.status, detail || `Request failed (${res.status}).`);
  }
  return data as T;
}

const post = <T>(path: string, body?: unknown, planId?: string) =>
  request<T>(path, {
    method: "POST",
    body:
      body instanceof FormData
        ? body
        : body === undefined
          ? undefined
          : JSON.stringify(body),
    planId,
  });

export const api = {
  samples: () => request<Sample[]>("/api/samples"),
  health: () =>
    request<{ ok: boolean; llm: boolean; offline: boolean }>("/api/health"),
  createPlan: (body: {
    type: "vibe" | "text" | "sample";
    text?: string;
    sample?: string;
  }) =>
    post<{
      id: string;
      edit_token: string;
      status: string;
      rehearsal_id?: string;
    }>("/api/plans", body),
  uploadPlan: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return post<{ id: string; edit_token: string; status: string }>(
      "/api/plans",
      fd,
    );
  },
  plan: (id: string) => request<PlanRow>(`/api/plans/${id}`),
  plans: (ids: string[]) =>
    request<
      (Pick<PlanRow, "id" | "title" | "destination" | "status" | "version"> & {
        start_date: string | null;
        updated_at: string;
        latest_rehearsal: { id: string; score: number } | null;
      })[]
    >(`/api/plans?ids=${ids.join(",")}`),
  patchPlan: (
    id: string,
    body: { doc?: unknown; title?: string; base_version?: number },
  ) =>
    request<{ plan: PlanRow; rehearsal: Rehearsal }>(`/api/plans/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
      planId: id,
    }),
  deletePlan: (id: string) =>
    request<void>(`/api/plans/${id}`, { method: "DELETE", planId: id }),
  rehearse: (id: string) =>
    post<Rehearsal>(`/api/plans/${id}/rehearse`, undefined, id),
  rehearsal: (id: string) => request<Rehearsal>(`/api/rehearsals/${id}`),
  fixes: (rehearsalId: string, breakpointId: string) =>
    post<{ fixes: Fix[]; message: string | null }>(
      `/api/rehearsals/${rehearsalId}/fixes`,
      { breakpoint_id: breakpointId },
    ),
  fixAll: (rehearsalId: string) =>
    post<{ fix: FixAll | null; message?: string }>(
      `/api/rehearsals/${rehearsalId}/fix-all`,
    ),
  applyFix: (fixId: string, planId: string) =>
    post<{ plan: PlanRow; rehearsal: Rehearsal }>(
      `/api/fixes/${fixId}/apply`,
      undefined,
      planId,
    ),
  share: (planId: string) =>
    post<{ token: string; path: string }>(
      `/api/plans/${planId}/share`,
      undefined,
      planId,
    ),
  shared: (token: string) =>
    request<{
      plan: PlanRow;
      rehearsal: Rehearsal | null;
      squad: { id: string; name: string; badge: Badge | null }[];
    }>(`/api/share/${token}`),
  join: (
    token: string,
    body: {
      name: string;
      budget_cap: number | null;
      must_dos: string[];
      vetoes: string[];
    },
  ) =>
    post<{
      traveller_id: string;
      badge: Badge;
      private: { spend_pp: number; budget_cap: number | null; over_by: number };
    }>(`/api/share/${token}/travellers`, body),
  checkin: (planId: string, body: { lat: number; lon: number; at?: string }) =>
    post<LiveResult>(`/api/plans/${planId}/live/checkin`, body, planId),
  places: (planId: string) =>
    request<PlacesResponse>(`/api/plans/${planId}/places`),
  leaveBy: (planId: string) =>
    request<{ plan_version: number; stops: Record<string, LeaveBy> }>(
      `/api/plans/${planId}/leave-by`,
    ),
  checklist: (planId: string) =>
    request<{ plan_version: number; items: ChecklistItem[] }>(
      `/api/plans/${planId}/checklist`,
    ),
  rainPlans: (planId: string) =>
    request<{ plan_version: number; places_ready: boolean; plans: RainPlan[] }>(
      `/api/plans/${planId}/rain-plans`,
    ),
  daySwaps: (planId: string) =>
    request<{ plan_version: number; forecast: boolean; swaps: DaySwap[] }>(
      `/api/plans/${planId}/day-swaps`,
    ),
  compare: (a: string, b: string) =>
    request<Comparison>(`/api/compare?a=${a}&b=${b}`),
  review: (planId: string) =>
    request<TripReview>(`/api/plans/${planId}/review`, { planId }),
  learn: (planId: string) =>
    post<{ shared: number; learned: Record<string, LearnedFactor> }>(
      `/api/plans/${planId}/learn`,
      {},
      planId,
    ),
  unlearn: (planId: string) =>
    request<{ shared: number; learned: Record<string, LearnedFactor> }>(
      `/api/plans/${planId}/learn`,
      { method: "DELETE", planId },
    ),
  whatIf: (planId: string, body: WhatIfChanges) =>
    post<{ rehearsal: Rehearsal; doc: PlanDoc }>(
      `/api/plans/${planId}/what-if`,
      body,
    ),
  replay: (planId: string) => post<unknown>(`/api/plans/${planId}/replay`),
  register: (email: string, password: string) =>
    post<AuthState>("/api/auth/register", { email, password }),
  login: (email: string, password: string) =>
    post<AuthState>("/api/auth/login", { email, password }),
};

export interface LiveResult {
  status: "on_time" | "late" | "early" | "not_today" | "day_done";
  message: string;
  late_min?: number;
  next_stop?: { id: string; name: string; arrive: string | null };
  result: Rehearsal | null;
  suggestions?: {
    summary: string;
    score_before: number;
    score_after: number;
  }[];
  fixed_result?: Rehearsal | null;
  leave_by?: LeaveBy | null;
}
