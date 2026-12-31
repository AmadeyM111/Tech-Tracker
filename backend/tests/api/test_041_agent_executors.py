"""Спека 041: агент-исполнитель на задаче, MCP list/claim/submit."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from tests.api.test_m20_t07_mcp_core import _list_names
from tests.api.test_m20_t08_mcp_tools import _call, _error_code, _payload
from tests.conftest import ApiEnv
from tests.projects_api_support import make_api_world, send
from tests.tasks_api_support import mk, task_url

TOKENS = "/api/v1/me/tokens"


async def _issue(
    env: ApiEnv, w: Any, who: str, name: str, *, read_only: bool = False
) -> tuple[str, str]:
    response = await send(env, w.tok(who), "POST", TOKENS, {"name": name, "read_only": read_only})
    assert response.status_code == 201, response.text
    body = response.json()
    return str(body["token"]), str(body["id"])


async def test_ac1_patch_assigns_agent_keeps_assignee(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    task_id = await mk(env, w, by="usr", assignee="usr")
    _raw, token_id = await _issue(env, w, "usr", "Юрмунг")
    before = (await send(env, w.tok("usr"), "GET", task_url(task_id))).json()
    patched = await send(
        env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": token_id}
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["agent"]["name"] == "Юрмунг"
    assert body["agent"]["id"] == token_id
    assert body["agent"]["stale"] is False
    assert body["agent"]["claimed"] is False
    assert body["assignee"]["id"] == before["assignee"]["id"]
    assert body["permissions"]["change_agent"] is True


async def test_ac2_foreign_or_readonly_token_rejected(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    task_id = await mk(env, w, by="usr", assignee="usr")
    _raw, foreign = await _issue(env, w, "ba", "Чужой")
    _raw_ro, readonly = await _issue(env, w, "usr", "Только чтение", read_only=True)
    foreign_r = await send(
        env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": foreign}
    )
    assert foreign_r.status_code == 422, foreign_r.text
    ro_r = await send(env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": readonly})
    assert ro_r.status_code == 422, ro_r.text


async def test_ac9_unassign_clears_agent(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    task_id = await mk(env, w, by="usr", assignee="usr")
    _raw, token_id = await _issue(env, w, "usr", "Юрмунг")
    assigned = await send(
        env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": token_id}
    )
    assert assigned.status_code == 200, assigned.text
    cleared = await send(env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": None})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["agent"] is None


async def test_ac3_list_agent_tasks_only_own_token(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    raw_a, id_a = await _issue(env, w, "usr", "Агент A")
    raw_b, id_b = await _issue(env, w, "usr", "Агент B")
    t1 = await mk(env, w, by="usr", assignee="usr", title="Одна")
    t2 = await mk(env, w, by="usr", assignee="usr", title="Две")
    t3 = await mk(env, w, by="usr", assignee="usr", title="Чужая очередь")
    for task_id, token_id in ((t1, id_a), (t2, id_a), (t3, id_b)):
        r = await send(env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": token_id})
        assert r.status_code == 200, r.text
    listed = _payload(await _call(env, raw_a, "list_agent_tasks", {}))
    ids = {item["id"] for item in listed["items"]}
    assert ids == {str(t1), str(t2)}
    for item in listed["items"]:
        assert set(item) == {"id", "title", "description"}
    assert listed["page"] == 1
    assert listed["page_size"] == 50
    assert listed["has_next"] is False


async def test_ac4_claim_is_atomic_and_idempotent(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    raw, token_id = await _issue(env, w, "usr", "Юрмунг")
    task_id = await mk(env, w, by="usr", assignee="usr")
    assigned = await send(
        env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": token_id}
    )
    assert assigned.status_code == 200, assigned.text
    first = _payload(await _call(env, raw, "claim_agent_task", {"task_id": str(task_id)}))
    second = _payload(await _call(env, raw, "claim_agent_task", {"task_id": str(task_id)}))
    assert first["id"] == second["id"] == str(task_id)
    assert first["status"] == second["status"] == "in_progress"
    card = (await send(env, w.tok("usr"), "GET", task_url(task_id))).json()
    assert card["agent"]["claimed"] is True
    assert card["status"] == "in_progress"


async def test_ac5_claim_foreign_or_unassigned_is_not_found(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    raw_a, id_a = await _issue(env, w, "usr", "Агент A")
    raw_b, _id_b = await _issue(env, w, "usr", "Агент B")
    task_id = await mk(env, w, by="usr", assignee="usr")
    assigned = await send(env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": id_a})
    assert assigned.status_code == 200, assigned.text
    other = await _call(env, raw_b, "claim_agent_task", {"task_id": str(task_id)})
    assert _error_code(other) == "not_found"
    cleared = await send(env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": None})
    assert cleared.status_code == 200, cleared.text
    missing = await _call(env, raw_a, "claim_agent_task", {"task_id": str(task_id)})
    assert _error_code(missing) == "not_found"


async def test_ac6_submit_writes_comment_and_review(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    raw, token_id = await _issue(env, w, "usr", "Юрмунг")
    task_id = await mk(env, w, by="usr", assignee="usr")
    await send(env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": token_id})
    claimed = _payload(await _call(env, raw, "claim_agent_task", {"task_id": str(task_id)}))
    assert claimed["status"] == "in_progress"
    submitted = _payload(
        await _call(
            env,
            raw,
            "submit_agent_result",
            {"task_id": str(task_id), "result": "Готово к проверке"},
        )
    )
    assert submitted["id"] == str(task_id)
    assert submitted["status"] == "review"
    comments = await send(env, w.tok("usr"), "GET", f"{task_url(task_id)}/comments")
    assert comments.status_code == 200, comments.text
    bodies = [item["body"] for item in comments.json()["items"]]
    assert "Готово к проверке" in bodies
    card = (await send(env, w.tok("usr"), "GET", task_url(task_id))).json()
    assert card["status"] == "review"


async def test_ac10_repeat_submit_at_review_does_not_duplicate_comment(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    raw, token_id = await _issue(env, w, "usr", "Юрмунг")
    task_id = await mk(env, w, by="usr", assignee="usr")
    await send(env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": token_id})
    _payload(await _call(env, raw, "claim_agent_task", {"task_id": str(task_id)}))
    first = _payload(
        await _call(
            env,
            raw,
            "submit_agent_result",
            {"task_id": str(task_id), "result": "Готово к проверке"},
        )
    )
    second = _payload(
        await _call(
            env,
            raw,
            "submit_agent_result",
            {"task_id": str(task_id), "result": "Повторная сдача"},
        )
    )
    assert first["status"] == second["status"] == "review"
    comments = await send(env, w.tok("usr"), "GET", f"{task_url(task_id)}/comments")
    assert comments.status_code == 200, comments.text
    bodies = [item["body"] for item in comments.json()["items"]]
    assert bodies.count("Готово к проверке") == 1
    assert "Повторная сдача" not in bodies


async def test_ac11_submit_after_reassignment_is_not_found(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    raw_a, id_a = await _issue(env, w, "usr", "Агент A")
    _raw_b, id_b = await _issue(env, w, "usr", "Агент B")
    task_id = await mk(env, w, by="usr", assignee="usr")
    await send(env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": id_a})
    _payload(await _call(env, raw_a, "claim_agent_task", {"task_id": str(task_id)}))
    submitted = _payload(
        await _call(
            env,
            raw_a,
            "submit_agent_result",
            {"task_id": str(task_id), "result": "Сдал до смены"},
        )
    )
    assert submitted["status"] == "review"
    moved = await send(env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": id_b})
    assert moved.status_code == 200, moved.text
    after_other = await _call(
        env, raw_a, "submit_agent_result", {"task_id": str(task_id), "result": "После смены"}
    )
    assert _error_code(after_other) == "not_found"
    comments = await send(env, w.tok("usr"), "GET", f"{task_url(task_id)}/comments")
    bodies = [item["body"] for item in comments.json()["items"]]
    assert "Сдал до смены" in bodies
    assert "После смены" not in bodies
    cleared = await send(env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": None})
    assert cleared.status_code == 200, cleared.text
    after_clear = await _call(
        env, raw_a, "submit_agent_result", {"task_id": str(task_id), "result": "После снятия"}
    )
    assert _error_code(after_clear) == "not_found"


async def test_ac7_submit_without_claim_is_422(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    raw, token_id = await _issue(env, w, "usr", "Юрмунг")
    task_id = await mk(env, w, by="usr", assignee="usr")
    await send(env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": token_id})
    result = await _call(
        env, raw, "submit_agent_result", {"task_id": str(task_id), "result": "Слишком рано"}
    )
    assert _error_code(result) == "validation_error"


async def test_ac8_readonly_hides_claim_and_submit(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    raw, _token_id = await _issue(env, w, "usr", "Чтение", read_only=True)
    names = await _list_names(env, raw)
    assert "list_agent_tasks" in names
    assert "claim_agent_task" not in names
    assert "submit_agent_result" not in names


async def test_revoked_token_is_stale_on_card(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    task_id = await mk(env, w, by="usr", assignee="usr")
    _raw, token_id = await _issue(env, w, "usr", "Юрмунг")
    await send(env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": token_id})
    revoked = await send(env, w.tok("usr"), "DELETE", f"{TOKENS}/{token_id}")
    assert revoked.status_code == 204, revoked.text
    card = (await send(env, w.tok("usr"), "GET", task_url(task_id))).json()
    assert card["agent"]["name"] == "Юрмунг"
    assert card["agent"]["stale"] is True
    assert UUID(card["agent"]["id"]) == UUID(token_id)


async def test_removed_member_loses_queue_and_claim(api_env: ApiEnv) -> None:
    from tests.projects_api_support import members_url

    env = api_env
    w = await make_api_world(env)
    raw, token_id = await _issue(env, w, "usr", "Worker")
    task_id = await mk(env, w, by="usr", assignee="usr")
    await send(env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": token_id})
    removed = await send(env, w.tok("ba"), "DELETE", members_url(w.project_id, w.uid("usr")))
    assert removed.status_code in (200, 204)
    assert not _payload(await _call(env, raw, "list_agent_tasks", {}))["items"]
    claim = await _call(env, raw, "claim_agent_task", {"task_id": str(task_id)})
    assert _error_code(claim) == "not_found"


async def test_late_result_cannot_reopen_done_task(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    raw, token_id = await _issue(env, w, "usr", "Worker")
    task_id = await mk(env, w, by="usr", assignee="usr")
    await send(env, w.tok("usr"), "PATCH", task_url(task_id), {"agent_token_id": token_id})
    args = {"task_id": str(task_id)}
    assert _payload(await _call(env, raw, "claim_agent_task", args))["status"] == "in_progress"
    done = await send(env, w.tok("usr"), "PATCH", task_url(task_id), {"status": "done"})
    assert done.status_code == 200
    late = await _call(env, raw, "submit_agent_result", {**args, "result": "late"})
    assert late["isError"]
    assert (await send(env, w.tok("usr"), "GET", task_url(task_id))).json()["status"] == "done"
