import type { ReactElement } from "react";

import { NotYetAvailable } from "../../components/NotYetAvailable";
import { PageHeader } from "../../components/PageHeader";
import { SystemStatus } from "./SystemStatus";

export function DashboardPage(): ReactElement {
  return (
    <>
      <PageHeader title="Home" />
      <div className="space-y-4">
        <SystemStatus />
        <NotYetAvailable
          what="The inventory overview (expiring soon, low stock, quick add)"
          checkpoint={3}
        />
      </div>
    </>
  );
}
