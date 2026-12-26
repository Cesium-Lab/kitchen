import type { ReactElement } from "react";

import { NotYetAvailable } from "../../components/NotYetAvailable";
import { PageHeader } from "../../components/PageHeader";

export function ShoppingPage(): ReactElement {
  return (
    <>
      <PageHeader title="Shopping" />
      <NotYetAvailable what="The shopping list" checkpoint={4} />
    </>
  );
}
