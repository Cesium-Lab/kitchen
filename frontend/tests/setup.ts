import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

import { setCsrfToken } from "../src/api/client";

afterEach(() => {
  cleanup();
  window.localStorage.clear();
  setCsrfToken(null);
});
