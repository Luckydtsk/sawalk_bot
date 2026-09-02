import type { MeResponse, ReviewItem, LeaderboardRow, PuzzleKind } from "./types";

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, {
    ...init,
    headers,
    credentials: "include",
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = (data as { message?: string }).message || "Не получилось выполнить запрос";
    throw new Error(message);
  }
  return data as T;
}

export const api = {
  login: (login: string, password: string) =>
    request<{ team: MeResponse["team"] }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ login, password }),
    }),
  logout: () => request("/api/auth/logout", { method: "POST" }),
  me: () => request<MeResponse>("/api/auth/me"),
  takeHint: (kind: PuzzleKind, number: number) =>
    request<{ text: string; photo_count: number; warning: string; has_photos: boolean }>(
      `/api/puzzles/${kind}/${number}/hint`,
      { method: "POST" },
    ),
  submitAnswer: (kind: PuzzleKind, number: number, photo: File, text?: string) => {
    const body = new FormData();
    body.append("photo", photo);
    if (text !== undefined) body.append("text", text);
    return request<{ ok: boolean; message: string; status: string }>(
      `/api/puzzles/${kind}/${number}/answer`,
      { method: "POST", body },
    );
  },
  submitBereal: (photo: File) => {
    const body = new FormData();
    body.append("photo", photo);
    return request<{ ok: boolean; message: string }>("/api/bereal/answer", { method: "POST", body });
  },
  leaderboard: () => request<{ items: LeaderboardRow[] }>("/api/leaderboard"),
  reviews: (teamId?: string, kind?: string) => {
    const params = new URLSearchParams();
    if (teamId) params.set("team_id", teamId);
    if (kind) params.set("kind", kind);
    const suffix = params.toString() ? `?${params}` : "";
    return request<{ items: ReviewItem[] }>(`/api/admin/reviews${suffix}`);
  },
  approve: (id: number) =>
    request(`/api/admin/reviews/${id}/approve`, { method: "POST" }),
  reject: (id: number) =>
    request(`/api/admin/reviews/${id}/reject`, { method: "POST" }),
  startBereal: (condition: string, duration: number, photo: File) => {
    const body = new FormData();
    body.append("condition", condition);
    body.append("duration_seconds", String(duration));
    body.append("photo", photo);
    return request("/api/admin/bereal", { method: "POST", body });
  },
  announce: (text: string) =>
    request("/api/admin/announcements", {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
  teams: (admins?: boolean) => {
    const q = admins === undefined ? "" : `?admins=${admins}`;
    return request<{ items: MeResponse["team"][] }>(`/api/admin/teams${q}`);
  },
  createTeam: (payload: { title: string; login: string; password: string; is_admin: boolean }) =>
    request("/api/admin/teams", { method: "POST", body: JSON.stringify(payload) }),
  updateTeam: (id: number, payload: { title?: string; is_active?: boolean }) =>
    request(`/api/admin/teams/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  resetPassword: (id: number, password: string) =>
    request(`/api/admin/teams/${id}/reset-password`, {
      method: "POST",
      body: JSON.stringify({ password }),
    }),
  audit: () =>
    request<{
      items: {
        id: number;
        action: string;
        details: string;
        created_at: string | null;
        actor: string | null;
      }[];
    }>("/api/admin/audit"),
};
