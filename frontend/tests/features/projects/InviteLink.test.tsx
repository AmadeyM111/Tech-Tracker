import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ru } from "../../../src/shared/i18n";
import { err, installFetch, j, NO_CONTENT, renderApp } from "../admin/helpers";
import { INVITE_GET, openMembersTab, PID, projectRoutes } from "./helpers";

const INVITE_POST = INVITE_GET.replace("GET", "POST");
const INVITE_DEL = INVITE_GET.replace("GET", "DELETE");
const TOKEN = "abcdefghijklmnopqrstuvwxyz012345";

describe("InviteLink (039)", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("creates a link, copies it, and rotates", async () => {
    const writeText = vi.fn(async () => undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    let token = TOKEN;
    const f = installFetch(
      projectRoutes(["business_access", "project_create", "task_assign_others"], {
        [INVITE_GET]: () => j(200, { active: token === TOKEN ? false : true, expires_at: "2027-01-03T00:00:00Z" }),
        [INVITE_POST]: () => {
          const current = token;
          token = "ABCDEFGHIJKLMNOPQRSTUVWXYZ012345";
          return j(200, { token: current, expires_at: "2027-01-03T00:00:00Z" });
        },
      }),
    );
    renderApp(`/projects/${PID}`);
    await openMembersTab();
    fireEvent.click(await screen.findByRole("button", { name: ru["projects.invite_create"] }));
    const url = (await screen.findByLabelText(ru["projects.invite_url_label"])) as HTMLInputElement;
    expect(url.value).toContain(`/invite/${TOKEN}`);
    fireEvent.click(screen.getByRole("button", { name: ru["projects.invite_copy"] }));
    await waitFor(() => expect(writeText).toHaveBeenCalledTimes(1));
    expect(writeText).toHaveBeenCalledWith(expect.stringContaining(`/invite/${TOKEN}`));
    expect(screen.getByText(ru["projects.invite_copied"])).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: ru["projects.invite_rotate"] }));
    await waitFor(() => expect(f.count(INVITE_POST)).toBe(2));
    Reflect.deleteProperty(navigator, "clipboard");
  });

  it("revokes an active link", async () => {
    let active = true;
    installFetch(
      projectRoutes(["business_access", "project_create", "task_assign_others"], {
        [INVITE_GET]: () => j(200, { active, expires_at: active ? "2027-01-03T00:00:00Z" : null }),
        [INVITE_DEL]: () => {
          active = false;
          return NO_CONTENT();
        },
      }),
    );
    renderApp(`/projects/${PID}`);
    await openMembersTab();
    fireEvent.click(await screen.findByRole("button", { name: ru["projects.invite_revoke"] }));
    expect(await screen.findByText(ru["projects.invite_inactive"])).toBeTruthy();
  });

  it("hides the block when the user cannot manage members", async () => {
    installFetch(
      projectRoutes(["business_access"], {}, { detail: { permissions: { manage: false, manage_members: false, create_task: true, remove_self: true } } }),
    );
    renderApp(`/projects/${PID}`);
    await openMembersTab();
    expect(screen.queryByText(ru["projects.invite_title"])).toBeNull();
  });

  it("shows an API error from create", async () => {
    installFetch(
      projectRoutes(["business_access", "project_create", "task_assign_others"], {
        [INVITE_POST]: () => err(403, "forbidden"),
      }),
    );
    renderApp(`/projects/${PID}`);
    await openMembersTab();
    fireEvent.click(await screen.findByRole("button", { name: ru["projects.invite_create"] }));
    expect(await screen.findByRole("alert")).toBeTruthy();
  });
});
