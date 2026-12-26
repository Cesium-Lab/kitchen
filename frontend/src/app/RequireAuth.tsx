import type { ReactElement, ReactNode } from "react";
import { Navigate, useLocation } from "react-router";

import { errorMessage } from "../api/errors";
import { HouseholdProvider } from "../features/auth/household";
import { useMe } from "../features/auth/session";

export function RequireAuth({ children }: { children: ReactNode }): ReactElement {
  const me = useMe();
  const location = useLocation();

  if (me.isPending) {
    return (
      <p role="status" className="p-6 text-text-muted">
        Loading Kitchen…
      </p>
    );
  }
  if (me.isError) {
    return (
      <section role="alert" className="p-6">
        <p>{errorMessage(me.error)}</p>
        <button
          type="button"
          onClick={() => void me.refetch()}
          className="mt-3 min-h-11 rounded-lg border border-border px-4 font-medium"
        >
          Retry
        </button>
      </section>
    );
  }
  if (me.data === null) {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }
  return <HouseholdProvider me={me.data}>{children}</HouseholdProvider>;
}
