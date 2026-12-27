import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ApiError } from "../../shared/api/client";
import { errorMessage, t, type MessageKey } from "../../shared/i18n";
import { ConfirmDialog } from "../../shared/ui/ConfirmDialog";
import { ErrorAlert, useAlertState } from "../../shared/ui/ErrorAlert";
import { UserPicker } from "../../shared/ui/UserPicker";
import {
  addMember,
  changeOwner,
  deleteProject,
  getProject,
  listAllMembers,
  removeMember,
  updateProject,
  type ProjectDetail,
  type ProjectMember,
} from "./api";
import { BoardView } from "../boards/BoardView";
import { ProjectTaskList } from "../tasks/TaskList";
import { ActivityFeed } from "./ActivityFeed";
import { InviteLink } from "./InviteLink";
import { MemberAdd } from "./MemberAdd";
import { ProjectFields } from "./ProjectsPage";
import "./members.css";

type TabId = "board" | "tasks" | "members" | "activity";
const TABS: readonly TabId[] = ["board", "tasks", "members", "activity"];

const TAB_LABELS: Record<TabId, MessageKey> = {
  board: "projects.tab_board",
  tasks: "projects.tab_tasks",
  members: "projects.tab_members",
  activity: "projects.tab_activity",
};

const codeOf = (e: unknown): string => (e instanceof ApiError ? e.code : "unknown");

/** An id that is not a uuid is answered with 422: for the user it is "no such project". */
const loadCodeOf = (e: unknown): string => (e instanceof ApiError && e.status === 422 ? "not_found" : codeOf(e));

/** Roles that may own a project (spec 027 FR-7): a business admin or a user. */
const OWNER_ROLES: ReadonlyArray<ProjectMember["role"]> = ["business_admin", "user"];

/** A login breaks after its dots, never in the middle of a word (360 px, design review #43). */
function breakable(login: string): ReactNode[] {
  return login.split(".").flatMap((part, i, all) => (i < all.length - 1 ? [part, ".", <wbr key={i} />] : [part]));
}

export function ProjectPage({
  currentUserId,
  currentLogin,
  currentFirstName = null,
  currentLastName = null,
  currentRole = null,
}: {
  currentUserId: string;
  currentLogin: string;
  currentFirstName?: string | null;
  currentLastName?: string | null;
  /** Role of the current user from /me (decides whether an assignee may be chosen). */
  currentRole?: string | null;
}) {
  const { projectId = "" } = useParams();
  const project = useQuery({
    queryKey: ["projects", projectId],
    queryFn: () => getProject(projectId),
    retry: false,
  });
  if (project.data !== undefined) {
    return (
      <ProjectCard
        key={project.data.id}
        project={project.data}
        currentUserId={currentUserId}
        currentLogin={currentLogin}
        currentFirstName={currentFirstName}
        currentLastName={currentLastName}
        currentRole={currentRole}
      />
    );
  }
  return (
    <section className="ui-wide">
      <h1>{t("projects.project_title")}</h1>
      {project.isError ? (
        <>
          <ErrorAlert message={errorMessage(loadCodeOf(project.error))} />
          <p>
            <Link className="ui-btn-secondary" to="/projects">
              {t("projects.back_to_list")}
            </Link>
          </p>
        </>
      ) : (
        <p role="status">{t("admin.loading")}</p>
      )}
    </section>
  );
}

type Confirmation = "delete" | "leave";

function ProjectCard({
  project,
  currentUserId,
  currentLogin,
  currentFirstName,
  currentLastName,
  currentRole,
}: {
  project: ProjectDetail;
  currentUserId: string;
  currentLogin: string;
  currentFirstName: string | null;
  currentLastName: string | null;
  currentRole: string | null;
}) {
  const baseId = useId();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const alert = useAlertState();
  const busy = useRef(false);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const tabRefs = useRef<Partial<Record<TabId, HTMLButtonElement | null>>>({});
  const [pending, setPending] = useState(false);
  const [tab, setTab] = useState<TabId>("board");
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null);
  // Removing a participant asks first (spec 027 Q-10): it takes the project away from them.
  const [removing, setRemoving] = useState<ProjectMember["user"] | null>(null);
  // Handing the project over also asks first: the former owner loses its management (design review #43).
  const [transferring, setTransferring] = useState<ProjectMember["user"] | null>(null);
  const [name, setName] = useState(project.name);
  const [description, setDescription] = useState(project.description);
  const [search, setSearch] = useState("");

  // The card is a new screen: the focus goes to its heading (not left on <body>).
  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  const projectKey = ["projects", project.id] as const;
  const membersKey = ["projects", project.id, "members"] as const;
  const members = useQuery({
    queryKey: membersKey,
    queryFn: () => listAllMembers(project.id),
    retry: false,
  });
  const { permissions } = project;

  /** One action at a time; the error (if any) goes to the single alert region. */
  async function run(task: () => Promise<void>): Promise<void> {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    alert.clear();
    try {
      await task();
    } catch (e) {
      alert.show(errorMessage(codeOf(e)));
    }
    setConfirmation(null);
    setRemoving(null);
    setTransferring(null);
    busy.current = false;
    setPending(false);
  }

  /** Re-reads the card (rights, is_member) and the members: the key is their common prefix. */
  const reload = () => queryClient.invalidateQueries({ queryKey: projectKey });
  const focusHeading = () => headingRef.current?.focus();

  /** Leaves the screen of a project the user no longer has (deleted / left). */
  function leaveScreen(): void {
    queryClient.removeQueries({ queryKey: projectKey });
    navigate("/projects");
  }

  function onSave(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    const title = name.trim();
    if (title === "") {
      alert.show(errorMessage("validation_error"));
      return;
    }
    void run(async () => {
      const updated = await updateProject(project.id, { name: title, description });
      queryClient.setQueryData(projectKey, updated);
      setName(updated.name);
      setDescription(updated.description);
    });
  }

  function onTransfer(): void {
    if (transferring === null) return;
    const userId = transferring.id;
    void run(async () => {
      // Rights and fields come from the answer, not from the old card.
      const updated = await changeOwner(project.id, userId);
      queryClient.setQueryData(projectKey, updated);
      await queryClient.invalidateQueries({ queryKey: membersKey });
      focusHeading();
    }).then(() => {
      // The dialog and the button that opened it are gone: put the focus on the heading afterwards.
      setTimeout(focusHeading, 0);
    });
  }

  function onRemove(userId: string): void {
    if (userId === currentUserId) {
      // Own row: same consequence as "leave", same confirmation (FR-15a).
      setConfirmation("leave");
      return;
    }
    const target = (members.data ?? []).find((m) => m.user.id === userId);
    if (target !== undefined) setRemoving(target.user);
  }

  function onConfirmRemove(): void {
    if (removing === null) return;
    const userId = removing.id;
    void run(async () => {
      await removeMember(project.id, userId);
      await reload();
      focusHeading();
    });
  }

  function onConfirm(): void {
    if (confirmation === "delete") {
      void run(async () => {
        await deleteProject(project.id);
        leaveScreen();
      });
    } else if (confirmation === "leave") {
      void run(async () => {
        await removeMember(project.id, currentUserId);
        leaveScreen();
      });
    }
  }

  function onTabKey(event: KeyboardEvent<HTMLButtonElement>, index: number): void {
    const last = TABS.length - 1;
    let next: number;
    if (event.key === "ArrowRight") next = index === last ? 0 : index + 1;
    else if (event.key === "ArrowLeft") next = index === 0 ? last : index - 1;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = last;
    else return;
    event.preventDefault();
    const target = TABS[next];
    if (target === undefined) return;
    setTab(target);
    tabRefs.current[target]?.focus();
  }

  const all = members.data ?? [];
  const anyBlocked = all.some((m) => m.is_blocked);
  const needle = search.trim().toLowerCase();
  const candidates = all.filter(
    (m) =>
      m.user.id !== project.owner.id &&
      !m.is_blocked &&
      OWNER_ROLES.includes(m.role) &&
      m.user.login.toLowerCase().includes(needle),
  );
  const membersError = members.isError ? errorMessage(codeOf(members.error)) : null;
  const tabId = (id: TabId) => `${baseId}-tab-${id}`;
  const panelId = `${baseId}-panel`;
  // A panel with nothing to focus is itself reachable by keyboard. The "tasks" tab always
  // has the filters, the "members" tab only with a management / leave action.
  const panelHasFocusable =
    tab === "tasks" || (tab === "members" && (permissions.manage_members || permissions.remove_self));

  return (
    <section className="ui-wide">
      <h1 ref={headingRef} tabIndex={-1}>{project.name}</h1>
      <ErrorAlert message={alert.message ?? membersError} seq={alert.seq} />
      <p>
        <strong>{t("projects.owner_label")}</strong>: <span data-field="project-owner">{project.owner.login}</span>
      </p>
      <p data-field="description" className="ui-pre">
        {project.description === "" ? t("projects.description_none") : project.description}
      </p>

      {permissions.manage ? (
        <section aria-labelledby={`${baseId}-edit`}>
          <h2 id={`${baseId}-edit`}>{t("projects.edit_title")}</h2>
          <form data-form="edit-project" onSubmit={onSave} noValidate>
            <ProjectFields name={name} description={description} onName={setName} onDescription={setDescription} />
            <button type="submit">{t("projects.save")}</button>
          </form>
          <p>
            <button type="button" data-action="delete-project" onClick={() => setConfirmation("delete")}>
              {t("projects.delete")}
            </button>
          </p>
        </section>
      ) : null}

      {permissions.manage ? (
        <section data-section="owner" aria-labelledby={`${baseId}-owner`}>
          <h2 id={`${baseId}-owner`}>{t("projects.owner_title")}</h2>
          <div className="ui-field">
            <label htmlFor={`${baseId}-owner-search`}>{t("projects.owner_search_label")}</label>
            <input
              id={`${baseId}-owner-search`}
              type="search"
              name="owner_search"
              autoComplete="off"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          {members.isPending ? (
            <p role="status">{t("admin.loading")}</p>
          ) : candidates.length === 0 ? (
            <p>{t("projects.owner_none")}</p>
          ) : (
            <ul className="ui-list">
              {candidates.map((m) => (
                <li key={m.user.id} data-owner-candidate={m.user.id}>
                  <span className="owner-login">{breakable(m.user.login)}</span>
                  <button
                    type="button"
                    data-action="transfer-owner"
                    aria-label={t("projects.owner_transfer_aria", { login: m.user.login })}
                    onClick={() => setTransferring(m.user)}
                  >
                    {t("projects.owner_transfer")}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}

      <div role="tablist" aria-label={t("projects.tabs_label")} className="ui-tabs">
        {TABS.map((id, i) => (
          <button
            key={id}
            id={tabId(id)}
            ref={(el) => {
              tabRefs.current[id] = el;
            }}
            type="button"
            role="tab"
            data-tab={id}
            aria-selected={tab === id ? "true" : "false"}
            aria-controls={panelId}
            tabIndex={tab === id ? 0 : -1}
            onClick={() => setTab(id)}
            onKeyDown={(e) => onTabKey(e, i)}
          >
            {t(TAB_LABELS[id])}
          </button>
        ))}
      </div>

      <div role="tabpanel" id={panelId} aria-labelledby={tabId(tab)} tabIndex={panelHasFocusable ? undefined : 0}>
        <h2>{t(TAB_LABELS[tab])}</h2>
        {tab === "board" ? (
          <BoardView
            projectId={project.id}
            canCreate={permissions.create_task}
            canPickAssignee={currentRole === "business_admin"}
            currentUser={{
              id: currentUserId,
              login: currentLogin,
              first_name: currentFirstName,
              last_name: currentLastName,
            }}
          />
        ) : null}
        {tab === "tasks" ? (
          <ProjectTaskList
            projectId={project.id}
            members={all}
            canCreate={permissions.create_task}
            actorRole={currentRole}
            currentUser={{
              id: currentUserId,
              login: currentLogin,
              first_name: currentFirstName,
              last_name: currentLastName,
            }}
          />
        ) : null}
        {tab === "members" ? (
          <>
            {permissions.manage_members ? <InviteLink projectId={project.id} /> : null}
            {permissions.manage_members && currentRole === "user" ? (
              <MemberAdd projectId={project.id} onAdded={reload} />
            ) : null}
            {permissions.manage_members && currentRole !== "user" ? (
              <UserPicker
                label={t("projects.member_add_label")}
                busy={pending}
                quietError
                onSelect={(user) =>
                  void run(async () => {
                    await addMember(project.id, user.id);
                    await reload();
                  })
                }
              />
            ) : null}
            {members.isPending ? (
              <p role="status">{t("admin.loading")}</p>
            ) : all.length === 0 ? (
              <p>{t("projects.members_empty")}</p>
            ) : (
              <table className="ui-table member-table" aria-label={t("projects.members_list_label")}>
                <thead>
                  <tr>
                    <th scope="col">{t("projects.col_login")}</th>
                    <th scope="col">{t("projects.col_role")}</th>
                    {anyBlocked ? <th scope="col">{t("projects.col_blocked")}</th> : null}
                    {permissions.manage_members ? <th scope="col">{t("projects.col_actions")}</th> : null}
                  </tr>
                </thead>
                <tbody>
                  {all.map((m) => (
                    <tr key={m.user.id} data-user-id={m.user.id}>
                      <td data-field="login" data-label={t("projects.col_login")}>{m.user.login}</td>
                      <td data-field="role" data-label={t("projects.col_role")}>
                        {t(m.is_owner ? "projects.member_role_owner" : "projects.member_role_member")}
                      </td>
                      {anyBlocked ? (
                        <td data-field="blocked" data-label={t("projects.col_blocked")}>
                          {m.is_blocked ? t("projects.member_blocked") : null}
                        </td>
                      ) : null}
                      {permissions.manage_members ? (
                        <td data-field="actions">
                          {m.is_owner ? null : (
                          <button
                            type="button"
                            data-action="remove-member"
                            aria-label={t("projects.member_remove_aria", { login: m.user.login })}
                            onClick={() => onRemove(m.user.id)}
                          >
                            {t("projects.member_remove")}
                          </button>
                          )}
                        </td>
                      ) : null}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {permissions.remove_self ? (
              <p>
                <button type="button" data-action="leave-project" onClick={() => setConfirmation("leave")}>
                  {t("projects.leave")}
                </button>
              </p>
            ) : null}
          </>
        ) : null}
        {tab === "activity" ? <ActivityFeed projectId={project.id} /> : null}
      </div>

      {transferring === null ? null : (
        <ConfirmDialog
          title={t("projects.owner_transfer_title", { login: transferring.login })}
          message={t("projects.owner_transfer_message", { name: project.name, login: transferring.login })}
          confirmLabel={t("projects.owner_transfer")}
          pending={pending}
          onConfirm={onTransfer}
          onCancel={() => setTransferring(null)}
        />
      )}

      {removing === null ? null : (
        <ConfirmDialog
          title={t("projects.member_remove_title")}
          message={t("projects.member_remove_message", { login: removing.login, name: project.name })}
          confirmLabel={t("projects.member_remove")}
          pending={pending}
          onConfirm={onConfirmRemove}
          onCancel={() => setRemoving(null)}
        />
      )}

      {confirmation === null ? null : (
        <ConfirmDialog
          title={t(confirmation === "delete" ? "projects.delete_title" : "projects.leave_title")}
          message={t(confirmation === "delete" ? "projects.delete_message" : "projects.leave_message", {
            name: project.name,
          })}
          pending={pending}
          onConfirm={onConfirm}
          onCancel={() => setConfirmation(null)}
        />
      )}
    </section>
  );
}
