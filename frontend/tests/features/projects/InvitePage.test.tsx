import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { ru } from "../../../src/shared/i18n";
import { err, installFetch, j, meWith, NO_CONTENT, renderApp, where } from "../admin/helpers";
import { clearInviteToken } from "../../../src/features/projects/inviteStorage";

const TOKEN = "abcdefghijklmnopqrstuvwxyz012345";
const PID = "44444444-4444-4444-8444-444444444444";
const PREVIEW = `GET /api/v1/invites/${TOKEN}`;
const ACCEPT = `POST /api/v1/invites/${TOKEN}/accept`;
const ME = "GET /api/v1/me";

const preview = {
  project_id: PID,
  project_name: "Альфа",
  expires_at: "2027-01-03T00:00:00Z",
};

describe("InvitePage (039)", () => {
  afterEach(() => {
    clearInviteToken();
  });

  it("stores the token and shows login for a guest", async () => {
    installFetch({
      [ME]: () => err(401, "not_authenticated"),
      [PREVIEW]: () => j(200, preview),
    });
    renderApp(`/invite/${TOKEN}`);
    expect(await screen.findByText(ru["invite.guest_lead"].replace("{name}", "Альфа"))).toBeTruthy();
    expect(screen.getByRole("link", { name: ru["invite.login"] }).getAttribute("href")).toBe("/login");
    expect(screen.getByRole("link", { name: ru["invite.register"] }).getAttribute("href")).toBe("/register");
    expect(sessionStorage.getItem("gtrack.invite.token")).toBe(TOKEN);
  });

  it("accepts the invite for a signed-in user and opens the project", async () => {
    const f = installFetch({
      [ME]: () => j(200, meWith(["business_access"], "user")),
      [PREVIEW]: () => j(200, preview),
      [ACCEPT]: () => NO_CONTENT(),
      [`GET /api/v1/projects/${PID}`]: () =>
        j(200, {
          id: PID,
          name: "Альфа",
          description: "",
          owner: { id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", login: "owner" },
          task_count: 0,
          is_member: true,
          created_at: "2026-11-01T00:00:00Z",
          updated_at: "2026-11-01T00:00:00Z",
          permissions: { manage: false, manage_members: false, create_task: true, remove_self: true },
        }),
      [`GET /api/v1/projects/${PID}/members`]: () => j(200, { items: [], page: 1, page_size: 50, has_next: false }),
      [`GET /api/v1/projects/${PID}/board`]: () =>
        j(200, { project: { id: PID, name: "Альфа" }, columns: [] }),
    });
    renderApp(`/invite/${TOKEN}`);
    fireEvent.click(await screen.findByRole("button", { name: ru["invite.accept"] }));
    await waitFor(() => expect(f.count(ACCEPT)).toBe(1));
    await waitFor(() => expect(where()).toBe(`/projects/${PID}`));
    expect(sessionStorage.getItem("gtrack.invite.token")).toBeNull();
  });

  it("shows not_found for a spent link and clears the stored token", async () => {
    sessionStorage.setItem("gtrack.invite.token", TOKEN);
    installFetch({
      [ME]: () => err(401, "not_authenticated"),
      [PREVIEW]: () => err(404, "not_found"),
    });
    renderApp(`/invite/${TOKEN}`);
    expect(await screen.findByText(ru["invite.invalid"])).toBeTruthy();
    await waitFor(() => expect(sessionStorage.getItem("gtrack.invite.token")).toBeNull());
  });
});
