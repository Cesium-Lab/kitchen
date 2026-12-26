import type { ErrorEnvelope } from "./client";

/** A failed API call, carrying the §5.3 error envelope fields. */
export class ApiRequestError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;
  readonly requestId: string | null;

  constructor(status: number, envelope: ErrorEnvelope | undefined) {
    super(envelope?.error.message ?? `Request failed (${String(status)})`);
    this.name = "ApiRequestError";
    this.status = status;
    this.code = envelope?.error.code ?? "UNKNOWN";
    this.details = envelope?.error.details ?? {};
    this.requestId = envelope?.error.request_id ?? null;
  }
}

type FetchResult<T> = { data?: T; error?: unknown; response: Response };

/** Return data or throw ApiRequestError. Network failures propagate as TypeError. */
export function unwrap<T>(result: FetchResult<T>): T {
  if (result.response.ok && result.error === undefined) {
    return result.data as T;
  }
  const envelope = isEnvelope(result.error) ? result.error : undefined;
  throw new ApiRequestError(result.response.status, envelope);
}

function isEnvelope(value: unknown): value is ErrorEnvelope {
  return typeof value === "object" && value !== null && "error" in value;
}

export function isUnauthenticated(error: unknown): boolean {
  return error instanceof ApiRequestError && error.status === 401;
}

/** Human message for display; never includes request internals. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiRequestError) return error.message;
  if (error instanceof TypeError) return "Can't reach the Kitchen server. Check your connection.";
  return "Something went wrong. Please retry.";
}
