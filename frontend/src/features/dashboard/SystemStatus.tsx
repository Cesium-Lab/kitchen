import { useQuery } from "@tanstack/react-query";
import type { ReactElement } from "react";

import { api, type ReadyStatus } from "../../api/client";

type StatusResult = { kind: "ready" | "not_ready"; body: ReadyStatus };

async function fetchReadiness(): Promise<StatusResult> {
  const { data, error } = await api.GET("/api/v1/health/ready");
  if (data) return { kind: "ready", body: data };
  // A 503 still carries a typed ReadyStatus body describing what is wrong; any other
  // failure is an error envelope.
  if ("status" in error) return { kind: "not_ready", body: error };
  throw new Error(error.error.message);
}

/** Server health. ``onlyProblems`` (Home) renders nothing while all is well. */
export function SystemStatus({
  onlyProblems = false,
}: {
  onlyProblems?: boolean;
}): ReactElement | null {
  const query = useQuery({ queryKey: ["health", "ready"], queryFn: fetchReadiness, retry: false });

  let message: string;
  let tone: "ok" | "warn" | "muted" = "muted";
  if (query.isPending) {
    message = "Checking the Kitchen server…";
  } else if (query.isError) {
    message = "Can't reach the Kitchen server. Check your connection and retry.";
    tone = "warn";
  } else if (query.data.kind === "ready") {
    message = "Server ready. Database connected and schema up to date.";
    tone = "ok";
  } else if (query.data.body.database === "unreachable") {
    message = "Server is running but cannot reach its database.";
    tone = "warn";
  } else {
    message = "Server is running but its database schema needs migrating.";
    tone = "warn";
  }

  if (onlyProblems && tone !== "warn") return null;
  return (
    <section
      aria-labelledby="system-status-heading"
      className="rounded-xl border border-border bg-surface p-4"
    >
      <h2 id="system-status-heading" className="text-sm font-medium text-text-muted">
        System status
      </h2>
      <p
        role="status"
        className={`mt-1 ${tone === "warn" ? "text-warning" : tone === "ok" ? "text-accent" : ""}`}
      >
        {tone === "warn" ? <span className="font-semibold">Attention: </span> : null}
        {message}
      </p>
      {query.isError || query.data?.kind === "not_ready" ? (
        <button
          type="button"
          onClick={() => void query.refetch()}
          className="mt-3 min-h-11 rounded-lg border border-border px-4 font-medium hover:bg-surface-muted"
        >
          Retry
        </button>
      ) : null}
    </section>
  );
}
