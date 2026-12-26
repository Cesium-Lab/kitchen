import type { ReactElement } from "react";
import { Link } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { Section } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useAllProducts } from "../inventory/api";
import { useThresholds } from "../shopping/api";
import { ThresholdEditor } from "../shopping/ThresholdEditor";

/** Every low-stock alert in one place, editable in line (set new ones on a product). */
export function ThresholdsSection(): ReactElement {
  const { householdId } = useHousehold();
  const thresholds = useThresholds(householdId);
  const products = useAllProducts(householdId);
  return (
    <Section
      title="Low-stock alerts"
      description="Shopping suggests products that drop below these amounts. Add one from any product's page."
    >
      {thresholds.isPending ? <p role="status">Loading…</p> : null}
      <ErrorText error={thresholds.error ?? products.error} />
      {thresholds.data?.length === 0 ? <p className="text-text-muted">No alerts yet.</p> : null}
      <ul aria-label="Low-stock alerts" className="space-y-3">
        {thresholds.data?.map((state) => {
          const product = products.data?.find((p) => p.id === state.product_id);
          return (
            <li key={state.product_id} className="border-b border-border pb-3 last:border-b-0">
              <Link
                to={`/inventory/products/${state.product_id}`}
                className="font-semibold underline-offset-2 hover:underline"
              >
                {state.product_name}
              </Link>
              {product ? (
                <ThresholdEditor
                  key={state.threshold?.updated_at ?? "none"}
                  householdId={householdId}
                  product={product}
                  state={state}
                  compact
                />
              ) : (
                <p className="text-sm text-text-muted">Archived product.</p>
              )}
            </li>
          );
        })}
      </ul>
    </Section>
  );
}
