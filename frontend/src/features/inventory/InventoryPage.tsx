import type { ReactElement } from "react";

import { NotYetAvailable } from "../../components/NotYetAvailable";
import { PageHeader } from "../../components/PageHeader";

export function InventoryPage(): ReactElement {
  return (
    <>
      <PageHeader title="Inventory" />
      <NotYetAvailable what="Inventory tracking" checkpoint={2} />
    </>
  );
}
