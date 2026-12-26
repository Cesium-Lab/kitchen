import type { ReactElement } from "react";
import { isRouteErrorResponse, useRouteError } from "react-router";

import { NotFoundPage } from "./NotFoundPage";

export function RouteError(): ReactElement {
  const error = useRouteError();
  if (isRouteErrorResponse(error) && error.status === 404) return <NotFoundPage />;
  return (
    <section role="alert" className="p-4">
      <h1 className="text-2xl font-semibold">Something went wrong</h1>
      <p className="mt-2 text-text-muted">Reload the page to try again.</p>
    </section>
  );
}
