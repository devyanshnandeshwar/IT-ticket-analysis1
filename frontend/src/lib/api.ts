export const SESSION_KEY = "relay-session";

export type Ticket = {
  id: string;
  title: string;
  description: string;
  business_context?: string;
  category_hint?: string;
  application: string;
  application_version: string;
  impact: string | null;
  urgency: string | null;
  environment: string;
  assignment_group: string;
  handling_mode: "manual" | "assisted";
  created_at: string;
  recommended_at: string | null;
  resolved_at: string | null;
  status: string;
  simulated: boolean;
};
export type Hit = {
  id: string;
  source_type: string;
  resolution_notes?: string;
  resolution_success?: boolean;
  resolution_category?: string;
  approval_status?: string;
  applicable_versions?: string[];
  duplicate_basis?: string | null;
  version: string;
  title: string;
  text: string;
  category: string;
  subcategory: string;
  application: string;
  environment: string;
  status: string;
  assignment_group: string;
  score: number;
  relation: string;
  relevance_reason: string;
  synthetic: boolean;
  reviewed: boolean;
  created_at: string;
};
export type Resolution = {
  id: string;
  title: string;
  steps: {
    text: string;
    evidence: { source_id: string; source_version: string; excerpt: string }[];
  }[];
  verification: string;
};
export type Analysis = {
  id: string;
  analysis_id: string;
  classification: {
    category: string;
    subcategory: string;
    priority: string | null;
    priority_assessment?: {
      priority: string | null;
      impact: string | null;
      urgency: string | null;
      status: "suggested" | "confirmed_context" | "needs_information";
      requires_review: boolean;
      sources: { impact: string | null; urgency: string | null };
      excerpts: { impact: string | null; urgency: string | null };
      basis: string;
      missing_information: string[];
    };
    confidence: number | null;
    confidence_kind: string;
    evidence_strength: string;
    route?: string;
    model?: string | null;
    routing_reason?: string;
    requires_review?: boolean;
    basis?: string;
    evidence_ids?: string[];
    ticket_excerpt?: string;
  };
  resolution_paths: Resolution[];
  ticket_matches: Hit[];
  kb_matches: Hit[];
  questions: string[];
  diagnostics: { source_id: string; question: string }[];
  warnings: string[];
  disposition: string;
  scope?:
    | "supported"
    | "needs_information"
    | "out_of_scope"
    | "invalid_request"
    | "pending_review"
    | "hardware_review";
  scope_message?: string | null;
  retrieval_mode: string;
  provider: string;
  degraded: boolean;
  notice: string;
  created_at: string;
};
export type Metrics = {
  cohorts: Record<
    "manual" | "assisted",
    { total: number; resolved: number; mttr_seconds: number | null }
  >;
  improvement_percent: number | null;
  simulated: boolean;
  notice: string;
};
const configured = process.env.NEXT_PUBLIC_API_BASE_URL;
export const API_BASE = (configured || "http://localhost:8000").replace(
  /\/$/,
  "",
);
const pending = new Map<string, string>();
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export async function api<T>(
  path: string,
  token: string | null,
  body?: unknown,
): Promise<T> {
  if (
    !configured &&
    typeof window !== "undefined" &&
    !["localhost", "127.0.0.1"].includes(window.location.hostname)
  ) {
    throw new Error(
      "API address is missing. Set NEXT_PUBLIC_API_BASE_URL and rebuild the frontend.",
    );
  }
  const signature = `${token}:${path}:${JSON.stringify(body)}`;
  if (body !== undefined && !pending.has(signature))
    pending.set(signature, crypto.randomUUID());
  const response = await fetch(API_BASE + path, {
    method: body === undefined ? "GET" : "POST",
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(body !== undefined
        ? {
            "Content-Type": "application/json",
            "Idempotency-Key": pending.get(signature)!,
          }
        : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(60000),
  });
  const data = await response.json();
  if (!response.ok) {
    const detail =
      typeof data.detail === "string"
        ? data.detail
        : "Check the form fields and try again.";
    throw new ApiError(response.status, detail);
  }
  pending.delete(signature);
  return data as T;
}
