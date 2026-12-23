import type { ChatResponse, CommitResult, DashboardResponse, Health, PreviewResponse } from "./types";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      /* not JSON */
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export interface DashboardFilters {
  start_date?: string;
  end_date?: string;
  category?: string;
  account?: string;
  merchant?: string;
  type?: string;
}

export const api = {
  health: () => request<Health>("/api/health"),
  preview: (files: File[], mapping?: Record<string, string>) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    if (mapping && Object.keys(mapping).length) fd.append("column_mapping", JSON.stringify(mapping));
    return request<PreviewResponse>("/api/upload/preview", { method: "POST", body: fd });
  },
  commit: (token: string) =>
    request<CommitResult>("/api/upload/commit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ preview_token: token }),
    }),
  clear: () => request<{ deleted: number }>("/api/transactions", { method: "DELETE" }),
  dashboard: (f: DashboardFilters) => {
    const q = new URLSearchParams();
    Object.entries(f).forEach(([k, v]) => v && q.append(k, v));
    return request<DashboardResponse>(`/api/dashboard?${q}`);
  },
  chat: (message: string, conversation_id: string | null) =>
    request<ChatResponse>("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, conversation_id }),
    }),
};
