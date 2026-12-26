import { useMemo, useState, type ReactElement, type ReactNode } from "react";

import type { MeResponse } from "../../api/client";
import { HouseholdContext, type HouseholdState } from "./householdContext";

const STORAGE_KEY = "kitchen.activeHousehold";

function readStored(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function store(householdId: string): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, householdId);
  } catch {
    // Remembering the choice is a convenience only.
  }
}

/** Active household: the remembered one if still a member, else the first membership. */
export function HouseholdProvider({
  me,
  children,
}: {
  me: MeResponse;
  children: ReactNode;
}): ReactElement {
  const [preferred, setPreferred] = useState<string | null>(readStored);
  const value = useMemo<HouseholdState | null>(() => {
    const membership =
      me.memberships.find((m) => m.household_id === preferred) ?? me.memberships[0];
    if (!membership) return null;
    return {
      householdId: membership.household_id,
      membership,
      memberships: me.memberships,
      isOwner: membership.role === "owner",
      selectHousehold: (id: string) => {
        store(id);
        setPreferred(id);
      },
    };
  }, [me, preferred]);

  if (value === null) {
    return (
      <section className="p-4">
        <h1 className="text-2xl font-semibold">No household yet</h1>
        <p className="mt-2 text-text-muted">
          Your account isn't a member of any household. Ask a household owner to add you.
        </p>
      </section>
    );
  }
  return <HouseholdContext.Provider value={value}>{children}</HouseholdContext.Provider>;
}
