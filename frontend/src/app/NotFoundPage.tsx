import type { ReactElement } from "react";
import { Link } from "react-router";

export function NotFoundPage(): ReactElement {
  return (
    <section>
      <h1 className="text-2xl font-semibold">Page not found</h1>
      <p className="mt-2 text-text-muted">That page doesn't exist in Kitchen.</p>
      <Link
        to="/"
        className="mt-4 inline-flex min-h-11 items-center font-medium text-accent underline"
      >
        Go to Home
      </Link>
    </section>
  );
}
