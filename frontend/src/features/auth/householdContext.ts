import { createContext, useContext } from "react";

import type { MeResponse } from "../../api/client";

export type Membership = MeResponse["memberships"][number];

export type HouseholdState = {
  householdId: string;
  membership: Membership;
  memberships: Membership[];
  isOwner: boolean;
  selectHousehold: (householdId: string) => void;
};

export const HouseholdContext = createContext<HouseholdState | null>(null);

export function useHousehold(): HouseholdState {
  const value = useContext(HouseholdContext);
  if (value === null) throw new Error("useHousehold must be used inside HouseholdProvider");
  return value;
}
