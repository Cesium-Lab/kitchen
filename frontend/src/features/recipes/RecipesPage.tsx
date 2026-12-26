import type { ReactElement } from "react";

import { NotYetAvailable } from "../../components/NotYetAvailable";
import { PageHeader } from "../../components/PageHeader";

export function RecipesPage(): ReactElement {
  return (
    <>
      <PageHeader title="Recipes" />
      <NotYetAvailable what="Recipes" checkpoint={5} />
    </>
  );
}
