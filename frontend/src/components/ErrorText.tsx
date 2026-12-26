import type { ReactElement } from "react";

import { errorMessage } from "../api/errors";

export function ErrorText({ error }: { error: unknown }): ReactElement | null {
  if (!error) return null;
  return (
    <p role="alert" className="mt-2 text-sm text-danger">
      {errorMessage(error)}
    </p>
  );
}
