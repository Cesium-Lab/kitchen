import { useState, type SubmitEvent, type ReactElement } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router";

import { ApiRequestError, errorMessage } from "../../api/errors";
import { CesiumMark } from "../../platform";
import { safeNextPath } from "./nextPath";
import { useLogin, useMe } from "./session";

function loginErrorMessage(error: unknown): string {
  if (error instanceof ApiRequestError) {
    if (error.status === 401) return "Email or password is incorrect.";
    if (error.status === 429) {
      const seconds = Number(error.details.retry_after_seconds ?? 0);
      const minutes = Math.max(1, Math.ceil(seconds / 60));
      return `Too many sign-in attempts. Try again in about ${String(minutes)} minute${minutes === 1 ? "" : "s"}.`;
    }
  }
  return errorMessage(error);
}

export function LoginPage(): ReactElement {
  const [params] = useSearchParams();
  const next = safeNextPath(params.get("next"));
  const navigate = useNavigate();
  const me = useMe();
  const login = useLogin();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  if (me.data) return <Navigate to={next} replace />;

  const onSubmit = (event: SubmitEvent<HTMLFormElement>): void => {
    event.preventDefault();
    login.mutate(
      { email, password },
      {
        onSuccess: () => {
          void navigate(next, { replace: true });
        },
        onError: () => {
          setPassword("");
        },
      },
    );
  };

  return (
    <main className="flex min-h-dvh items-center justify-center px-4 py-10">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center gap-3">
          <CesiumMark width={36} height={36} />
          <h1 className="text-2xl font-semibold tracking-tight">Sign in to Kitchen</h1>
        </div>
        <form
          onSubmit={onSubmit}
          className="space-y-4 rounded-xl border border-border bg-surface p-5"
          noValidate
        >
          {login.isError ? (
            <p role="alert" className="rounded-lg border border-danger/40 p-3 text-danger">
              {loginErrorMessage(login.error)}
            </p>
          ) : null}
          <div>
            <label htmlFor="login-email" className="block text-sm font-medium">
              Email
            </label>
            <input
              id="login-email"
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
              }}
              className="mt-1 block min-h-11 w-full rounded-lg border border-border bg-bg px-3"
            />
          </div>
          <div>
            <label htmlFor="login-password" className="block text-sm font-medium">
              Password
            </label>
            <input
              id="login-password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
              }}
              className="mt-1 block min-h-11 w-full rounded-lg border border-border bg-bg px-3"
            />
          </div>
          <button
            type="submit"
            disabled={login.isPending || !email || !password}
            className="min-h-11 w-full rounded-lg bg-accent px-4 font-semibold text-accent-contrast disabled:opacity-60"
          >
            {login.isPending ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </div>
    </main>
  );
}
