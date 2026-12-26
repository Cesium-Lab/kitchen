import type { ReactElement } from "react";

import { ErrorText } from "../../components/ErrorText";
import { Section, secondaryButton } from "../../components/Section";
import { useLogout, useMe } from "../auth/session";

export function ProfileSection(): ReactElement {
  const me = useMe();
  const logout = useLogout();
  const user = me.data?.user;
  return (
    <Section title="Profile">
      {user ? (
        <dl className="grid gap-1 sm:grid-cols-[8rem_1fr]">
          <dt className="text-text-muted">Name</dt>
          <dd>{user.display_name}</dd>
          <dt className="text-text-muted">Email</dt>
          <dd className="break-all">{user.login_email ?? "Single sign-on"}</dd>
        </dl>
      ) : null}
      <button
        type="button"
        disabled={logout.isPending}
        onClick={() => {
          logout.mutate();
        }}
        className={`${secondaryButton} mt-4`}
      >
        {logout.isPending ? "Signing out…" : "Sign out"}
      </button>
      <ErrorText error={logout.error} />
    </Section>
  );
}
