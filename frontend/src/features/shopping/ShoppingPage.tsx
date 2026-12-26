import { useState, type ReactElement, type SubmitEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { inputClass, primaryButton, secondaryButton, Section } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useAllProducts, type Product } from "../inventory/api";
import { isValidQuantity } from "../inventory/decimal";
import { defaultUnit, itemAmountText, unitChoices } from "./amounts";
import {
  useAddItem,
  useCreateList,
  usePurchases,
  useRemoveItem,
  useShoppingList,
  useShoppingLists,
  useSuggestions,
  useUpdateItem,
  type AmountUnit,
  type ItemCreate,
  type ShoppingItem,
} from "./api";
import { LowStockRow } from "./LowStockRow";
import { useDeferredTicks } from "./useDeferredTicks";

const DAY = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" });

/** Local calendar day of a timestamp, e.g. "Dec 26". */
function dayText(timestamp: string): string {
  return DAY.format(new Date(timestamp));
}

function ProductSelect({
  products,
  value,
  onChange,
  label,
}: {
  products: Product[];
  value: string;
  onChange: (id: string) => void;
  label: string;
}): ReactElement {
  return (
    <label className="block">
      <span className="text-sm font-medium">{label}</span>
      <select
        value={value}
        onChange={(e) => {
          onChange(e.target.value);
        }}
        className={`${inputClass} mt-1`}
      >
        <option value="">None (just a note)</option>
        {products.map((p) => (
          <option key={p.id} value={p.id}>
            {p.brand ? `${p.name} · ${p.brand}` : p.name}
          </option>
        ))}
      </select>
    </label>
  );
}

function AmountFields({
  product,
  quantity,
  unit,
  onQuantity,
  onUnit,
}: {
  product: Product | null;
  quantity: string;
  unit: AmountUnit;
  onQuantity: (v: string) => void;
  onUnit: (v: AmountUnit) => void;
}): ReactElement {
  const choices = unitChoices(product);
  return (
    <div className="flex gap-2">
      <label className="w-24">
        <span className="text-sm font-medium">Amount</span>
        <input
          inputMode="decimal"
          placeholder="optional"
          value={quantity}
          onChange={(e) => {
            onQuantity(e.target.value);
          }}
          className={`${inputClass} mt-1`}
        />
      </label>
      <label className="w-32">
        <span className="text-sm font-medium">Unit</span>
        <select
          value={unit}
          onChange={(e) => {
            onUnit(e.target.value as AmountUnit);
          }}
          className={`${inputClass} mt-1`}
        >
          {choices.map((c) => (
            <option key={c.value} value={c.value}>
              {c.label}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}

/** Keep a chosen unit only while it fits the product; otherwise use the default. */
function fitUnit(unit: AmountUnit, product: Product | null): AmountUnit {
  return unitChoices(product).some((c) => c.value === unit) ? unit : defaultUnit(product);
}

function AddItemForm({
  householdId,
  listId,
}: {
  householdId: string;
  listId: string;
}): ReactElement {
  const products = useAllProducts(householdId);
  const add = useAddItem(householdId);
  const [label, setLabel] = useState("");
  const [productId, setProductId] = useState("");
  const [quantity, setQuantity] = useState("");
  const [unit, setUnit] = useState<AmountUnit>("each");
  const [problem, setProblem] = useState<string | null>(null);
  const product = products.data?.find((p) => p.id === productId) ?? null;
  const effectiveUnit = fitUnit(unit, product);

  const submit = (event: SubmitEvent<HTMLFormElement>): void => {
    event.preventDefault();
    const text = label.trim();
    if (!text && !product) {
      setProblem("Type what to buy or choose a saved product.");
      return;
    }
    if (quantity.trim() && !isValidQuantity(quantity)) {
      setProblem("Enter an amount greater than zero, or leave it empty.");
      return;
    }
    setProblem(null);
    const body: ItemCreate = {
      ...(text ? { label: text } : {}),
      ...(product ? { product_id: product.id } : {}),
      ...(quantity.trim() ? { quantity: quantity.trim(), unit: effectiveUnit } : {}),
    };
    add.mutate(
      { listId, body },
      {
        onSuccess: () => {
          setLabel("");
          setProductId("");
          setQuantity("");
        },
      },
    );
  };

  return (
    <form onSubmit={submit} noValidate className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block">
          <span className="text-sm font-medium">What to buy</span>
          <input
            maxLength={120}
            placeholder={product ? product.name : "e.g. paper towels"}
            value={label}
            onChange={(e) => {
              setLabel(e.target.value);
            }}
            className={`${inputClass} mt-1`}
          />
        </label>
        <ProductSelect
          products={products.data ?? []}
          value={productId}
          onChange={(id) => {
            setProductId(id);
            const next = products.data?.find((p) => p.id === id) ?? null;
            setUnit(defaultUnit(next));
          }}
          label="Saved product (optional)"
        />
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <AmountFields
          product={product}
          quantity={quantity}
          unit={effectiveUnit}
          onQuantity={setQuantity}
          onUnit={setUnit}
        />
        <button type="submit" disabled={add.isPending} className={primaryButton}>
          Add to list
        </button>
      </div>
      {problem ? (
        <p role="alert" className="text-sm text-danger">
          {problem}
        </p>
      ) : null}
      <ErrorText error={add.error} />
    </form>
  );
}

function ItemEditor({
  householdId,
  item,
  products,
  onDone,
}: {
  householdId: string;
  item: ShoppingItem;
  products: Product[];
  onDone: () => void;
}): ReactElement {
  const update = useUpdateItem(householdId);
  const [label, setLabel] = useState(item.label);
  const [productId, setProductId] = useState(item.product_id ?? "");
  const [quantity, setQuantity] = useState(item.target?.display_quantity ?? "");
  const [unit, setUnit] = useState<AmountUnit>(item.target?.display_unit ?? "each");
  const [problem, setProblem] = useState<string | null>(null);
  const product = products.find((p) => p.id === productId) ?? null;
  const effectiveUnit = fitUnit(unit, product);

  const submit = (event: SubmitEvent<HTMLFormElement>): void => {
    event.preventDefault();
    if (!label.trim()) {
      setProblem("The item needs a name.");
      return;
    }
    if (quantity.trim() && !isValidQuantity(quantity)) {
      setProblem("Enter an amount greater than zero, or leave it empty.");
      return;
    }
    setProblem(null);
    update.mutate(
      {
        item,
        body: {
          label: label.trim(),
          product_id: productId || null,
          ...(quantity.trim()
            ? { quantity: quantity.trim(), unit: effectiveUnit }
            : { quantity: null, unit: null }),
        },
      },
      { onSuccess: onDone },
    );
  };

  return (
    <form onSubmit={submit} noValidate className="mt-2 space-y-3 rounded-lg bg-surface-muted p-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block">
          <span className="text-sm font-medium">Name</span>
          <input
            maxLength={120}
            value={label}
            onChange={(e) => {
              setLabel(e.target.value);
            }}
            className={`${inputClass} mt-1`}
          />
        </label>
        <ProductSelect
          products={products}
          value={productId}
          onChange={(id) => {
            setProductId(id);
            const next = products.find((p) => p.id === id);
            if (next && next.id !== item.product_id) setLabel(next.name);
          }}
          label="Saved product"
        />
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <AmountFields
          product={product}
          quantity={quantity}
          unit={effectiveUnit}
          onQuantity={setQuantity}
          onUnit={setUnit}
        />
        <button type="submit" disabled={update.isPending} className={secondaryButton}>
          Save
        </button>
        <button type="button" onClick={onDone} className={secondaryButton}>
          Cancel
        </button>
      </div>
      {problem ? (
        <p role="alert" className="text-sm text-danger">
          {problem}
        </p>
      ) : null}
      <ErrorText error={update.error} />
    </form>
  );
}

function ItemRow({
  householdId,
  item,
  products,
  checked,
  onToggle,
}: {
  householdId: string;
  item: ShoppingItem;
  products: Product[];
  checked: boolean;
  onToggle: (checked: boolean) => void;
}): ReactElement {
  const update = useUpdateItem(householdId);
  const remove = useRemoveItem(householdId);
  const [editing, setEditing] = useState(false);
  const product = products.find((p) => p.id === item.product_id) ?? null;
  const amount = itemAmountText(item, product?.package_label);
  return (
    <li className="border-b border-border py-2 last:border-b-0">
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex min-h-11 min-w-0 flex-1 cursor-pointer items-center gap-3">
          <input
            type="checkbox"
            checked={checked}
            onChange={(e) => {
              onToggle(e.target.checked);
            }}
            className="size-5 accent-[var(--cs-accent)]"
          />
          <span className="min-w-0">
            <span className={`font-medium ${checked ? "text-text-muted line-through" : ""}`}>
              {item.label}
            </span>
            {amount ? <span className="text-text-muted"> · {amount}</span> : null}
            {item.notes ? (
              <span className="block text-sm text-text-muted">{item.notes}</span>
            ) : null}
          </span>
        </label>
        {item.product_id ? (
          <Link
            to={`/inventory/products/${item.product_id}`}
            className="text-sm text-accent underline"
            aria-label={`Open ${item.product_name ?? item.label}`}
          >
            Product
          </Link>
        ) : null}
        <button
          type="button"
          aria-label={`Edit ${item.label}`}
          aria-expanded={editing}
          onClick={() => {
            setEditing((v) => !v);
          }}
          className={secondaryButton}
        >
          Edit
        </button>
        <button
          type="button"
          aria-label={`Remove ${item.label}`}
          disabled={remove.isPending}
          onClick={() => {
            remove.mutate(item);
          }}
          className={secondaryButton}
        >
          Remove
        </button>
      </div>
      {editing ? (
        <ItemEditor
          householdId={householdId}
          item={item}
          products={products}
          onDone={() => {
            setEditing(false);
          }}
        />
      ) : null}
      <ErrorText error={update.error ?? remove.error} />
    </li>
  );
}

function Suggestions({
  householdId,
  listId,
}: {
  householdId: string;
  listId: string;
}): ReactElement | null {
  const suggestions = useSuggestions(householdId, listId);
  if (suggestions.isError) return <ErrorText error={suggestions.error} />;
  if (!suggestions.data?.length) return null;
  return (
    <Section
      title="Running low"
      description="Below the low-stock alerts you set, after what's already on your lists."
    >
      <ul aria-label="Running low" className="space-y-2">
        {suggestions.data.map((s) => (
          <LowStockRow key={s.product_id} householdId={householdId} item={s} />
        ))}
      </ul>
    </Section>
  );
}

function Trips({ householdId }: { householdId: string }): ReactElement | null {
  const purchases = usePurchases(householdId);
  if (purchases.isError) return <ErrorText error={purchases.error} />;
  if (!purchases.data?.length) return null;
  return (
    <Section title="Shopping trips">
      <ul aria-label="Shopping trips" className="space-y-2">
        {purchases.data.slice(0, 5).map((trip) => {
          const names = [...new Set(trip.lines.map((l) => l.label))];
          return (
            <li key={trip.id} className="border-b border-border pb-2 last:border-b-0">
              <p>
                <Link
                  to={`/shopping/trips/${trip.id}`}
                  className="font-medium underline-offset-2 hover:underline"
                >
                  {dayText(trip.occurred_at)}
                </Link>
                {trip.merchant ? <span> · {trip.merchant}</span> : null}
                <span className="text-text-muted">
                  {" "}
                  · {names.length} item{names.length === 1 ? "" : "s"}
                </span>
                {trip.recorded_total ? (
                  <span className="text-text-muted">
                    {" "}
                    · {trip.recorded_total} {trip.currency} recorded
                    {trip.priced_line_count < trip.line_count
                      ? ` (${String(trip.priced_line_count)} of ${String(trip.line_count)} priced)`
                      : ""}
                  </span>
                ) : null}
              </p>
              <p className="text-sm text-text-muted">{names.join(", ")}</p>
            </li>
          );
        })}
      </ul>
      <Link to="/shopping/trips" className="mt-2 inline-block font-medium text-accent underline">
        All trips and receipt photos
      </Link>
    </Section>
  );
}

function NoLists({ householdId }: { householdId: string }): ReactElement {
  const create = useCreateList(householdId);
  return (
    <Section title="No shopping list">
      <button
        type="button"
        disabled={create.isPending}
        onClick={() => {
          create.mutate("Shopping list");
        }}
        className={primaryButton}
      >
        Start a shopping list
      </button>
      <ErrorText error={create.error} />
    </Section>
  );
}

export function ShoppingPage(): ReactElement {
  const { householdId } = useHousehold();
  const [params, setParams] = useSearchParams();
  const lists = useShoppingLists(householdId);
  const products = useAllProducts(householdId);
  const requested = params.get("list");
  const listId = lists.data?.find((l) => l.id === requested)?.id ?? lists.data?.[0]?.id ?? null;
  const list = useShoppingList(householdId, listId);
  const ticks = useDeferredTicks(householdId, listId);
  const navigate = useNavigate();
  const [leaving, setLeaving] = useState(false);
  const done = params.get("done");

  if (lists.isPending) return <p role="status">Loading…</p>;
  if (lists.isError) return <ErrorText error={lists.error} />;

  const items = list.data?.items ?? [];
  const toBuy = items.filter((i) => ticks.statusOf(i) === "open");
  const inCart = items.filter((i) => ticks.statusOf(i) === "checked");
  const row = (item: ShoppingItem): ReactElement => (
    <ItemRow
      key={`${item.id}:${String(item.version)}`}
      householdId={householdId}
      item={item}
      products={products.data ?? []}
      checked={ticks.statusOf(item) === "checked"}
      onToggle={(checked) => {
        ticks.toggle(item, checked);
      }}
    />
  );

  return (
    <>
      <PageHeader title="Shopping" />
      <div className="space-y-4">
        {done ? (
          <p role="status" className="rounded-lg border border-accent/50 p-3">
            {done}
          </p>
        ) : null}
        {lists.data.length > 1 ? (
          <label className="block max-w-xs">
            <span className="text-sm font-medium">List</span>
            <select
              value={listId ?? ""}
              onChange={(e) => {
                setParams({ list: e.target.value });
              }}
              className={`${inputClass} mt-1`}
            >
              {lists.data.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </select>
          </label>
        ) : null}
        {!listId ? <NoLists householdId={householdId} /> : null}
        {listId ? (
          <>
            <Section title="Add an item">
              <AddItemForm householdId={householdId} listId={listId} />
            </Section>
            <Section
              title={list.data?.name ?? "Shopping list"}
              description="Tick items as they go in the cart. Ticking doesn't add stock; check out when you're done."
            >
              {list.isPending ? <p role="status">Loading…</p> : null}
              <ErrorText error={list.error ?? ticks.error} />
              {list.data && items.length === 0 ? (
                <p className="text-text-muted">Nothing on the list.</p>
              ) : null}
              {toBuy.length ? <ul aria-label="To buy">{toBuy.map(row)}</ul> : null}
              {inCart.length ? (
                <>
                  <h3 className="mt-4 font-semibold">In the cart</h3>
                  <ul aria-label="In the cart">{inCart.map(row)}</ul>
                  <button
                    type="button"
                    disabled={leaving}
                    onClick={() => {
                      setLeaving(true);
                      // Send pending ticks first so the review shows every ticked item.
                      void ticks.flush().finally(() => {
                        void navigate(`/shopping/checkout?list=${listId}`);
                      });
                    }}
                    className={`${primaryButton} mt-3`}
                  >
                    Check out {inCart.length} item{inCart.length === 1 ? "" : "s"}
                  </button>
                </>
              ) : null}
            </Section>
            <Suggestions householdId={householdId} listId={listId} />
            {list.data?.recently_purchased.length ? (
              <Section title="Recently bought">
                <ul aria-label="Recently bought" className="text-sm">
                  {list.data.recently_purchased.slice(0, 8).map((item) => (
                    <li key={item.id}>
                      {item.label}
                      {item.purchased_at ? (
                        <span className="text-text-muted"> · {dayText(item.purchased_at)}</span>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </Section>
            ) : null}
            <Trips householdId={householdId} />
          </>
        ) : null}
      </div>
    </>
  );
}
