import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { ApiError } from "../../shared/api/client";
import { errorMessage, t } from "../../shared/i18n";
import { ErrorAlert, useAlertState } from "../../shared/ui/ErrorAlert";
import { createProjectInvite, getProjectInvite, revokeProjectInvite } from "./api";
import { inviteUrl } from "./inviteStorage";

const WHEN = new Intl.DateTimeFormat("ru-RU", {
  timeZone: "Europe/Moscow",
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export function InviteLink({ projectId }: { projectId: string }) {
  const queryClient = useQueryClient();
  const alert = useAlertState();
  const status = useQuery({
    queryKey: ["projects", projectId, "invite"],
    queryFn: () => getProjectInvite(projectId),
    retry: false,
  });
  const [token, setToken] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [pending, setPending] = useState(false);

  async function refresh(): Promise<void> {
    await queryClient.invalidateQueries({ queryKey: ["projects", projectId, "invite"] });
  }

  async function create(): Promise<void> {
    if (pending) return;
    setPending(true);
    setCopied(false);
    alert.clear();
    try {
      const created = await createProjectInvite(projectId);
      setToken(created.token);
      await refresh();
    } catch (e) {
      alert.show(errorMessage(e instanceof ApiError ? e.code : "unknown"));
    }
    setPending(false);
  }

  async function copy(): Promise<void> {
    if (token === null) return;
    try {
      await navigator.clipboard.writeText(inviteUrl(token));
      setCopied(true);
    } catch {
      alert.show(t("projects.invite_copy_failed"));
    }
  }

  async function revoke(): Promise<void> {
    if (pending) return;
    setPending(true);
    alert.clear();
    setCopied(false);
    try {
      await revokeProjectInvite(projectId);
      setToken(null);
      await refresh();
    } catch (e) {
      alert.show(errorMessage(e instanceof ApiError ? e.code : "unknown"));
    }
    setPending(false);
  }

  const active = status.data?.active === true;
  const expires = status.data?.expires_at ?? null;

  return (
    <section className="invite-link" data-form="invite-link">
      <h3>{t("projects.invite_title")}</h3>
      {status.isPending ? <p role="status">{t("admin.loading")}</p> : null}
      {status.isError ? (
        <ErrorAlert message={errorMessage(status.error instanceof ApiError ? status.error.code : "unknown")} />
      ) : null}
      {status.data !== undefined && !active ? <p>{t("projects.invite_inactive")}</p> : null}
      {active && expires !== null ? (
        <p>{t("projects.invite_active", { when: WHEN.format(new Date(expires)) })}</p>
      ) : null}
      {token !== null ? (
        <p>
          <input
            className="invite-url"
            readOnly
            value={inviteUrl(token)}
            aria-label={t("projects.invite_url_label")}
            onFocus={(e) => e.currentTarget.select()}
          />
        </p>
      ) : null}
      <div className="invite-actions">
        {!active ? (
          <button type="button" data-action="invite-create" disabled={pending} onClick={() => void create()}>
            {t("projects.invite_create")}
          </button>
        ) : (
          <>
            {token !== null ? (
              <button type="button" data-action="invite-copy" onClick={() => void copy()}>
                {t("projects.invite_copy")}
              </button>
            ) : null}
            <button type="button" data-action="invite-rotate" disabled={pending} onClick={() => void create()}>
              {t("projects.invite_rotate")}
            </button>
            <button type="button" data-action="invite-revoke" disabled={pending} onClick={() => void revoke()}>
              {t("projects.invite_revoke")}
            </button>
          </>
        )}
      </div>
      {copied ? <p role="status">{t("projects.invite_copied")}</p> : null}
      <ErrorAlert message={alert.message} seq={alert.seq} />
    </section>
  );
}
