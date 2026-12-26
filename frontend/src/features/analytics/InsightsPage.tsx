import type { ReactElement } from "react";

import { NotYetAvailable } from "../../components/NotYetAvailable";
import { PageHeader } from "../../components/PageHeader";

export function InsightsPage(): ReactElement {
  return (
    <>
      <PageHeader title="Insights" />
      <NotYetAvailable what="Insights" checkpoint={6} />
    </>
  );
}
