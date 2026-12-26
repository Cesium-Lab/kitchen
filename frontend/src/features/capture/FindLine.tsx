import type { ReactElement } from "react";

import type { FoodFind } from "./api";
import { formatWhen } from "./dates";

export function FindLine({ find }: { find: FoodFind }): ReactElement {
  return (
    <span>
      <span className="font-semibold">{find.title}</span>
      {" · "}
      {find.location_text}
      {" · "}
      {find.happening_now ? <strong>happening now</strong> : formatWhen(find.starts_at)}
    </span>
  );
}
