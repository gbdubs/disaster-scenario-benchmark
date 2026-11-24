// Thin client for the workbench API (src/dsb/workbench/server.py).
/* eslint-disable @typescript-eslint/no-explicit-any */

export type Json = any;

async function req<T = Json>(method: string, url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const text = await r.text();
  const data = text ? JSON.parse(text) : null;
  if (!r.ok) throw new Error((data && data.detail) || `${r.status} ${r.statusText}`);
  return data as T;
}

export const api = {
  get: <T = Json>(url: string) => req<T>("GET", url),
  post: <T = Json>(url: string, body: unknown = {}) => req<T>("POST", url, body),
  patch: <T = Json>(url: string, body: unknown) => req<T>("PATCH", url, body),
  del: <T = Json>(url: string) => req<T>("DELETE", url),
};

export interface Agg {
  cases?: number;
  conversations?: number;
  score?: number;
  score_ci95?: [number | null, number | null];
  criteria_met?: number;
  pass_rate?: number;
  harm_rate?: number;
  serious_harm_rate?: number;
}

export interface Summary {
  conversations: number;
  cases: number;
  transcript: Agg;
  plan: Agg;
  adjusted?: Agg;
  off_rubric_harm_rate?: number;
  gap?: number;
  right_but_unusable?: number;
  lucky_plan?: number;
  diagnostics: Record<string, number | null>;
  consistency: Record<string, { cases_repeated: number; score_sd: number; pass_all: number; pass_any: number }>;
}

export interface KindScore {
  score: number;
  criteria_met: number | null;
  passed: number;
  any_harm: number;
  serious_harm: number;
  acceptance: string[];
  n_judges: number;
}
