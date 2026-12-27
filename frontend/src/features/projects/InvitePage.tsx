import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ApiError } from "../../shared/api/client";
import { errorMessage, t } from "../../shared/i18n";
import { ErrorAlert, useAlertState } from "../../shared/ui/ErrorAlert";
import { GTrackLogo } from "../../shared/ui/GTrackLogo";
import { me } from "../auth/session";
import "../auth/auth-screens.css";
import { acceptInvite, previewInvite } from "./api";
import { clearInviteToken, isInviteToken, saveInviteToken } from "./inviteStorage";

export function InvitePage() {
  const { token = "" } = useParams();
  const navigate = useNavigate();
  const alert = useAlertState();
  const busy = useRef(false);
  const [pending, setPending] = useState(false);
  const valid = isInviteToken(token);

  useEffect(() => {
    if (valid) saveInviteToken(token);
  }, [token, valid]);

  const preview = useQuery({
    queryKey: ["invites", token],
    queryFn: () => previewInvite(token),
    retry: false,
    enabled: valid,
  });
  const session = useQuery({
    queryKey: ["auth", "me"],
    queryFn: () => me(),
    retry: false,
    refetchOnWindowFocus: false,
  });

  useEffect(() => {
    if (preview.error instanceof ApiError && preview.error.status === 404) {
      clearInviteToken();
    }
  }, [preview.error]);

  const canAccept = session.data?.capabilities.includes("business_access") === true;
  const guest = session.error instanceof ApiError && session.error.status === 401;

  async function onAccept(): Promise<void> {
    if (busy.current || !valid) return;
    busy.current = true;
    setPending(true);
    alert.clear();
    try {
      await acceptInvite(token);
      const projectId = preview.data?.project_id;
      clearInviteToken();
      if (projectId !== undefined) {
        navigate(`/projects/${projectId}`, { replace: true });
      }
    } catch (e) {
      alert.show(errorMessage(e instanceof ApiError ? e.code : "unknown"));
      busy.current = false;
      setPending(false);
    }
  }

  const invalid =
    !valid || (preview.error instanceof ApiError && (preview.error.status === 404 || preview.error.code === "not_found"));

  return (
    <section className="ui-form login-card">
      <div className="ui-brand">
        <GTrackLogo />
        <h1>{t("invite.title")}</h1>
      </div>
      {preview.isPending && valid ? <p role="status">{t("app.loading")}</p> : null}
      {invalid ? <ErrorAlert message={t("invite.invalid")} /> : null}
      {preview.data !== undefined ? (
        <>
          {guest ? (
            <>
              <p>{t("invite.guest_lead", { name: preview.data.project_name })}</p>
              <div className="login-links">
                <Link to="/login">{t("invite.login")}</Link>
                <Link to="/register">{t("invite.register")}</Link>
              </div>
            </>
          ) : null}
          {canAccept ? (
            <>
              <p>{t("invite.member_lead", { name: preview.data.project_name })}</p>
              <button type="button" data-action="invite-accept" disabled={pending} onClick={() => void onAccept()}>
                {t("invite.accept")}
              </button>
            </>
          ) : null}
          {!guest && !canAccept && session.data !== undefined ? (
            <ErrorAlert message={errorMessage("forbidden")} />
          ) : null}
        </>
      ) : null}
      <ErrorAlert message={alert.message} seq={alert.seq} />
    </section>
  );
}
