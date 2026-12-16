export function getApiBaseUrl(): string {
  if (typeof window !== "undefined") {
    // Browser code always uses relative /api/... routes proxied by Next.js
    return "";
  }

  const configured = process.env.BACKEND_URL?.trim().replace(/\/+$/, "");
  if (configured) {
    return configured;
  }

  if (process.env.NODE_ENV === "production") {
    throw new Error("BACKEND_URL must be configured in production.");
  }
  return "http://127.0.0.1:8000";
}

export interface ApiBranch {
  id: number;
  code: string;
  name: string;
}

export interface ApiSemester {
  id: number;
  number: number;
  label: string;
}

export interface ApiSubjectOffering {
  id: string;
  branch_code: string;
  semester_number: number;
  offering_code: string | null;
}

export interface ApiSubject {
  id: string;
  official_code: string;
  official_name: string;
  needs_review: boolean;
  stored_papers_count: number;
  offerings: ApiSubjectOffering[];
}

export interface ApiSyllabusTopicNode {
  id: string;
  syllabus_topic_id: string;
  parent_node_id: string | null;
  node_type: "topic" | "subtopic" | string;
  sort_order: number;
  title: string;
  description: string | null;
  subtopics: ApiSyllabusTopicNode[];
}

export interface ApiSyllabusTopic {
  id: string;
  module_number: number;
  title: string;
  description: string | null;
  nodes?: ApiSyllabusTopicNode[];
}

export interface ApiSyllabusVersion {
  id: string;
  subject_id: string;
  version_label: string;
  effective_year: number | null;
  is_active: boolean;
  source_pdf_storage_key?: string | null;
  topics: ApiSyllabusTopic[];
}

export interface ApiSemesterSubjectModuleDraft {
  module_number: number;
  title: string;
  description: string | null;
}

export interface ApiExtractedSemesterSubjectDraft {
  subject_code: string;
  subject_name: string;
  offering_code: string | null;
  existing_subject_id: string | null;
  modules: ApiSemesterSubjectModuleDraft[];
  source_pages: number[];
  warnings: string[];
}

export interface ApiSemesterSyllabusExtractionResponse {
  source_pdf_storage_key: string;
  page_count: number;
  document_classification: string;
  branch_code: string;
  semester_number: number;
  version_label: string;
  effective_year: number | null;
  subjects: ApiExtractedSemesterSubjectDraft[];
}

export interface ApiSemesterSyllabusApproveResponse {
  approved_count: number;
}

export interface ApiPaper {
  id: string;
  subject_id: string | null;
  subject_code: string;
  subject_name: string;
  branch_code: string;
  semester_number: number;
  exam_type: string;
  exam_year: number;
  session: string | null;
  time_allotted: string | null;
  full_marks: number | null;
  original_filename: string;
  file_size_bytes: number;
  sha256_checksum: string;
  page_count: number | null;
  extraction_status: string;
  is_published: boolean;
  created_at: string;
}

export interface ApiExtractedQuestion {
  id: string;
  question_paper_id: string;
  page_number: number;
  exam_group?: string | null;
  question_number: string;
  marks: number;
  question_text: string;
  raw_extracted_text?: string | null;
  extraction_method?: string | null;
  validation_warnings?: string[] | null;
  ocr_confidence: number | null;
  review_status: string;
  is_published: boolean;
  created_at: string;
  updated_at: string;
}

export interface ApiAppearedPaperRef {
  paper_id: string;
  subject_code: string;
  branch_code: string;
  semester_number: number;
  exam_type: string;
  exam_year: number;
}

export interface ApiExplorerTopicNode {
  id: string;
  parent_node_id: string | null;
  node_type: "topic" | "subtopic" | "general" | string;
  sort_order: number;
  title: string;
  description: string | null;
  question_count: number;
  is_virtual?: boolean;
  subtopics: ApiExplorerTopicNode[];
}

export interface ApiExplorerModule {
  topic_id: string;
  module_number: number;
  title: string;
  question_count: number;
  nodes?: ApiExplorerTopicNode[];
}

export interface ApiExplorerQuestion {
  id: string;
  paper_id: string;
  page_number: number;
  question_number: string;
  marks: number;
  question_text: string;
  source_branch: string;
  source_semester: number;
  source_exam_type: string;
  source_year: number;
  verification_status: string;
  topic_ids: string[];
  topic_titles: string[];
  primary_topic_id?: string | null;
  primary_topic_title?: string | null;
  primary_node_id?: string | null;
  primary_node_title?: string | null;
  node_ids?: string[];
  node_titles?: string[];
  mapping_confidence?: number | null;
  mapping_verified?: boolean;
  is_cross_branch?: boolean;
  appeared_count: number;
  appeared_papers: ApiAppearedPaperRef[];
}

export interface ApiExplorerResponse {
  subject: ApiSubject;
  mode: string;
  modules: ApiExplorerModule[];
  questions: ApiExplorerQuestion[];
}

export interface ApiStructuredAnswerPayload {
  structured_for_marks: number;
  summary: string;
  sections: {
    heading?: string | null;
    body: string;
    bullets?: string[];
  }[];
  exam_tips?: string[];
}

export interface ApiAiAnswer {
  id: string;
  extracted_question_id: string;
  syllabus_version_id: string | null;
  marks_target: number;
  language: string;
  answer_format: string;
  answer_payload: ApiStructuredAnswerPayload;
  model_provider: string;
  model_name: string;
  prompt_version: string;
  verification_status: "ai_generated" | "admin_reviewed" | "verified" | string;
  cache_hit: boolean;
  created_at: string;
  updated_at: string;
}

export interface ApiAdminUser {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
}

export interface ApiTopicMappingReview {
  id: string;
  extracted_question_id: string;
  syllabus_topic_id: string;
  topic_title: string;
  module_number: number;
  match_type: string;
  confidence_score: number | null;
  needs_review: boolean;
}

export interface ApiSimilarityReview {
  id: string;
  similarity_type: string;
  confidence_score: number | null;
  is_confirmed: boolean;
  source_question: string;
  target_question: string;
}

export interface ApiAdminAnalyticsSummary {
  total_page_views: number;
  total_visits: number;
  estimated_unique_visitors: number;
  new_visitors: number;
  returning_visitors: number;
  traffic: {
    daily_events: number;
    weekly_events: number;
    monthly_events: number;
  };
  top_subjects: { entity_id: string; views: number; downloads: number }[];
  top_topics: { entity_id: string; views: number; downloads: number }[];
  top_papers: { entity_id: string; views: number; downloads: number }[];
  ai_cache_by_status: Record<string, number>;
}

export class ApiRequestError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

const RETRYABLE_WAKEUP_STATUSES = new Set([502, 503, 504]);
const COLD_START_BACKOFF_MS = [2000, 5000, 10000] as const;

type WakeupListener = (waking: boolean) => void;
const wakeupListeners = new Set<WakeupListener>();
let activeWakeupCount = 0;

export function subscribeServerWakeup(listener: WakeupListener): () => void {
  wakeupListeners.add(listener);
  listener(activeWakeupCount > 0);
  return () => {
    wakeupListeners.delete(listener);
  };
}

function adjustWakeupCount(delta: number) {
  const prev = activeWakeupCount > 0;
  activeWakeupCount = Math.max(0, activeWakeupCount + delta);
  const next = activeWakeupCount > 0;
  if (prev !== next) {
    for (const listener of wakeupListeners) {
      listener(next);
    }
  }
}

function sleepWithAbort(ms: number, signal?: AbortSignal | null): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(signal.reason ?? new DOMException("Aborted", "AbortError"));
      return;
    }
    const timer = setTimeout(() => {
      if (signal && onAbort) signal.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    const onAbort = signal
      ? () => {
          clearTimeout(timer);
          reject(signal.reason ?? new DOMException("Aborted", "AbortError"));
        }
      : null;
    if (signal && onAbort) {
      signal.addEventListener("abort", onAbort, { once: true });
    }
  });
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { token?: string | null } = {}
): Promise<T> {
  const { token, headers, ...rest } = options;
  const mergedHeaders = new Headers(headers);
  if (token) {
    mergedHeaders.set("Authorization", `Bearer ${token}`);
  }
  if (!(rest.body instanceof FormData) && rest.body && !mergedHeaders.has("Content-Type")) {
    mergedHeaders.set("Content-Type", "application/json");
  }

  const method = (rest.method ?? "GET").toUpperCase();
  const isIdempotent = method === "GET" || method === "HEAD";
  const maxRetries = isIdempotent ? COLD_START_BACKOFF_MS.length : 0;

  let res: Response | null = null;
  let notifiedWakeup = false;
  try {
    for (let attempt = 0; attempt <= maxRetries; attempt++) {
      try {
        res = await fetch(`${getApiBaseUrl()}${path}`, {
          ...rest,
          headers: mergedHeaders,
          credentials: "include",
        });
      } catch (err) {
        if (rest.signal?.aborted || !isIdempotent || attempt >= maxRetries) {
          throw err;
        }
        if (!notifiedWakeup) {
          notifiedWakeup = true;
          adjustWakeupCount(1);
        }
        await sleepWithAbort(COLD_START_BACKOFF_MS[attempt], rest.signal);
        continue;
      }

      if (RETRYABLE_WAKEUP_STATUSES.has(res.status) && isIdempotent && attempt < maxRetries) {
        if (!notifiedWakeup) {
          notifiedWakeup = true;
          adjustWakeupCount(1);
        }
        await sleepWithAbort(COLD_START_BACKOFF_MS[attempt], rest.signal);
        continue;
      }
      break;
    }
  } finally {
    if (notifiedWakeup) {
      adjustWakeupCount(-1);
    }
  }

  if (!res) {
    throw new Error("Request did not receive a response.");
  }

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const errData = await res.json();
      if (typeof errData?.detail === "string") {
        message = errData.detail;
      } else if (Array.isArray(errData?.detail) && errData.detail.length > 0) {
        message = errData.detail
          .map((item: { loc?: unknown[]; msg?: string }) => {
            const loc = Array.isArray(item.loc)
              ? item.loc.slice(1).join(".")
              : "";
            return loc ? `${loc}: ${item.msg ?? "Invalid value"}` : (item.msg ?? "Validation error");
          })
          .join("; ");
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiRequestError(message, res.status);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}
