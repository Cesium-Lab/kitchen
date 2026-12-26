import { useState, type ReactElement } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { inputClass, primaryButton, Section } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useAllProducts } from "../inventory/api";
import { useCopyStarter, useStarter, type StarterDetail } from "./api";
import { AvailabilityText } from "./AvailabilityText";
import { LinkedText } from "./LinkedText";

const UNIT_TEXT: Record<string, string> = { each: "", l: " L" };

function amountText(quantity: string | null, unit: string | null): string {
  if (!quantity || !unit) return "";
  return `${quantity}${UNIT_TEXT[unit] ?? ` ${unit}`} `;
}

export function StarterPage(): ReactElement {
  const { slug = "" } = useParams();
  const { householdId } = useHousehold();
  const detail = useStarter(householdId, slug);
  if (detail.isPending) return <p role="status">Loading…</p>;
  if (detail.isError) return <ErrorText error={detail.error} />;
  return <StarterView key={slug} detail={detail.data} />;
}

function StarterView({ detail }: { detail: StarterDetail }): ReactElement {
  const { householdId } = useHousehold();
  const navigate = useNavigate();
  const products = useAllProducts(householdId);
  const copy = useCopyStarter(householdId);
  const { starter } = detail;
  const [choices, setChoices] = useState<string[]>(() =>
    detail.matches.map((m) => m.product_id ?? ""),
  );

  return (
    <>
      <PageHeader title={starter.title} />
      <div className="space-y-4">
        {starter.description ? <p className="text-text-muted">{starter.description}</p> : null}
        <p className="text-sm text-text-muted">
          Starter recipe · {[starter.cuisine, ...starter.flavors, ...starter.tags].join(" · ")} ·{" "}
          {starter.yield_text ? `makes ${starter.yield_text}` : `${starter.base_servings} servings`}
        </p>
        <AvailabilityText availability={detail.availability} />

        <Section
          title="Ingredients"
          description={
            detail.copied_recipe_id
              ? undefined
              : "Matched to your products by name. Check the matches before copying; unlinked ingredients are just notes."
          }
        >
          <ul aria-label="Ingredients" className="divide-y divide-border">
            {starter.ingredients.map((ing, index) => {
              const match = detail.matches[index];
              return (
                <li key={`${ing.label}-${String(index)}`} className="py-2">
                  <p>
                    <span className="font-semibold">{amountText(ing.quantity, ing.unit)}</span>
                    {ing.label}
                    {ing.note ? <span className="text-text-muted"> ({ing.note})</span> : null}
                    {ing.optional ? <span className="text-text-muted"> · optional</span> : null}
                  </p>
                  {ing.links.length ? (
                    <p className="text-sm">
                      Or make it:{" "}
                      {ing.links.map((link, i) => (
                        <span key={link}>
                          {i ? " or " : ""}
                          <Link to={`/recipes/starters/${link}`} className="text-accent underline">
                            {detail.linked_titles[link] ?? link}
                          </Link>
                        </span>
                      ))}
                    </p>
                  ) : null}
                  {detail.copied_recipe_id ? null : (
                    <label className="mt-1 block max-w-sm">
                      <span className="sr-only">Product for {ing.label}</span>
                      <select
                        value={choices[index] ?? ""}
                        onChange={(e) => {
                          const next = [...choices];
                          next[index] = e.target.value;
                          setChoices(next);
                        }}
                        className={inputClass}
                      >
                        <option value="">
                          {match?.kind === "staple" ? "Pantry basic (not linked)" : "Not linked"}
                        </option>
                        {products.data?.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.name}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                </li>
              );
            })}
          </ul>
        </Section>

        <Section title="Method">
          <LinkedText className="whitespace-pre-line" text={starter.instructions} />
          {starter.references.length ? (
            <div className="mt-3 text-sm text-text-muted">
              <p>References:</p>
              <ul className="list-disc pl-5">
                {starter.references.map((url) => (
                  <li key={url}>
                    <a
                      href={url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="break-all text-accent underline"
                    >
                      {url}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          <p className="mt-1 text-xs text-text-muted">{starter.attribution}</p>
        </Section>

        {detail.copied_recipe_id ? (
          <Link
            to={`/recipes/${detail.copied_recipe_id}`}
            className={`${primaryButton} inline-flex items-center`}
          >
            Open your copy
          </Link>
        ) : (
          <>
            <ErrorText error={copy.error} />
            <button
              type="button"
              disabled={copy.isPending}
              onClick={() => {
                copy.mutate(
                  { slug: starter.slug, products: choices.map((c) => c || null) },
                  {
                    onSuccess: (recipe) => {
                      void navigate(`/recipes/${recipe.id}`);
                    },
                  },
                );
              }}
              className={primaryButton}
            >
              Copy to my recipes
            </button>
          </>
        )}
      </div>
    </>
  );
}
