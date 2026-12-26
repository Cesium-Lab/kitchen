import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { applyTheme, readThemePreference } from "../../platform";
import "../../styles/index.css";
import { DEMO_RECIPES } from "./demoData";
import { FlavorMap } from "./FlavorMap";

// Dev-only preview (frontend/flavor-map.html): the map on demo data, no API needed.
applyTheme(readThemePreference());
const root = document.getElementById("root");
if (!root) throw new Error("missing #root element");

createRoot(root).render(
  <StrictMode>
    <main className="mx-auto max-w-3xl p-4">
      <p className="text-sm font-semibold text-accent">Cesium Kitchen · demo data</p>
      <h1 className="mb-3 text-3xl font-extrabold tracking-tight">Flavor map</h1>
      <FlavorMap recipes={DEMO_RECIPES} initialCraving="charred and savory" />
    </main>
  </StrictMode>,
);
