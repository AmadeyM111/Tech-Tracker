"""Спека 039: ссылка-приглашение в проект (AC-1…AC-7)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import text

from app.core.clock import utcnow
from tests.conftest import ApiEnv
from tests.projects_api_support import (
    SOME_ID,
    error,
    make_api_world,
    members_url,
    pj,
    send,
)

INVITES = "/api/v1/invites"


def _invite(project_id: Any) -> str:
    return f"{pj(project_id)}/invite"


def _preview(token: str) -> str:
    return f"{INVITES}/{token}"


def _accept(token: str) -> str:
    return f"{INVITES}/{token}/accept"


async def _events(env: ApiEnv, action: str) -> list[Any]:
    rows = await env.execute(
        text(
            "SELECT actor_id, entity_id, project_id, in_audit "
            "FROM domain_event WHERE action = :a ORDER BY id"
        ).bindparams(a=action)
    )
    return list(rows or [])


async def test_ac1_owner_creates_invite_and_rotate_invalidates_previous(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    first = await send(env, w.tok("ba"), "POST", _invite(w.project_id))
    assert first.status_code == 200, first.text
    body = first.json()
    assert set(body) == {"token", "expires_at"}
    token = body["token"]
    assert token.isascii() and all(c.isalnum() or c in "-_" for c in token)
    assert len(token) >= 16
    expires = first.json()["expires_at"]
    parsed = datetime.fromisoformat(expires.replace("Z", "+00:00"))
    assert abs((parsed - utcnow()) - timedelta(days=7)) < timedelta(seconds=15)
    preview = await send(env, None, "GET", _preview(token))
    assert preview.status_code == 200, preview.text
    assert preview.json()["project_id"] == str(w.project_id)
    assert preview.json()["project_name"] == w.project_name

    second = await send(env, w.tok("ba"), "POST", _invite(w.project_id))
    assert second.status_code == 200, second.text
    assert second.json()["token"] != token
    gone = await send(env, None, "GET", _preview(token))
    assert error(gone) == (404, "not_found")
    created = await _events(env, "invite.created")
    assert len(created) == 2
    assert all(row.in_audit is True for row in created)


async def test_ac2_preview_without_cookie_and_invalid_tokens_are_404(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    created = await send(env, w.tok("ba"), "POST", _invite(w.project_id))
    token = created.json()["token"]
    ok = await send(env, None, "GET", _preview(token))
    assert ok.status_code == 200 and ok.json()["project_name"] == w.project_name
    assert "token" not in ok.json()
    assert error(await send(env, None, "GET", _preview("not-a-real-token-xx"))) == (
        404,
        "not_found",
    )
    await send(env, w.tok("ba"), "DELETE", _invite(w.project_id))
    assert error(await send(env, None, "GET", _preview(token))) == (404, "not_found")


async def test_ac3_accept_adds_member_and_writes_member_added(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    token = (await send(env, w.tok("ba"), "POST", _invite(w.project_id))).json()["token"]
    r = await send(env, w.tok("usr2"), "POST", _accept(token))
    assert r.status_code == 204, r.text
    listed = await send(env, w.tok("ba"), "GET", members_url(w.project_id) + "?page_size=100")
    logins = {m["user"]["login"] for m in listed.json()["items"]}
    assert w.login("usr2") in logins
    added = await _events(env, "member.added")
    assert [row.entity_id for row in added] == [w.uid("usr2")]
    assert added[0].project_id == w.project_id


async def test_ac4_already_member_accept_is_204_without_second_event(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    token = (await send(env, w.tok("ba"), "POST", _invite(w.project_id))).json()["token"]
    assert (await send(env, w.tok("usr"), "POST", _accept(token))).status_code == 204
    assert (await send(env, w.tok("usr"), "POST", _accept(token))).status_code == 204
    assert await _events(env, "member.added") == []


async def test_ac5_member_without_manage_is_403_non_member_is_404(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    assert error(await send(env, w.tok("usr"), "POST", _invite(w.project_id))) == (403, "forbidden")
    assert error(await send(env, w.tok("usr2"), "POST", _invite(w.project_id))) == (
        404,
        "not_found",
    )
    assert error(await send(env, w.tok("usr2"), "GET", _invite(w.project_id))) == (404, "not_found")
    missing = await send(env, w.tok("ba"), "POST", _invite(SOME_ID))
    assert error(missing) == (404, "not_found")


async def test_ac6_delete_revokes_and_repeat_is_204(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    token = (await send(env, w.tok("ba"), "POST", _invite(w.project_id))).json()["token"]
    assert (await send(env, w.tok("ba"), "DELETE", _invite(w.project_id))).status_code == 204
    assert error(await send(env, None, "GET", _preview(token))) == (404, "not_found")
    assert (await send(env, w.tok("ba"), "DELETE", _invite(w.project_id))).status_code == 204
    revoked = await _events(env, "invite.revoked")
    assert len(revoked) == 1 and revoked[0].in_audit is True
    status = await send(env, w.tok("ba"), "GET", _invite(w.project_id))
    assert status.status_code == 200
    assert status.json() == {"active": False, "expires_at": None}


async def test_ac7_accept_at_member_limit_is_422(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    async with env.sessionmaker() as session:
        from tests.factories import make_project_member, make_user

        for i in range(97):  # ba, ba2, usr already in; 3 + 97 = 100
            user = await make_user(session, workspace=w.ws, role="user", login=f"inv.{i:03d}")
            await make_project_member(
                session, project_id=w.project_id, user_id=user.id, workspace_id=w.ws.id
            )
        await session.commit()
    token = (await send(env, w.tok("ba"), "POST", _invite(w.project_id))).json()["token"]
    r = await send(env, w.tok("usr2"), "POST", _accept(token))
    assert error(r) == (422, "limit_reached")
    assert await _events(env, "member.added") == []


async def test_039_expired_invite_preview_is_404(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    token = (await send(env, w.tok("ba"), "POST", _invite(w.project_id))).json()["token"]
    async with env.sessionmaker() as session:
        await session.execute(
            text(
                "UPDATE project_invite SET expires_at = expires_at - interval '8 days' "
                "WHERE project_id = :p"
            ).bindparams(p=w.project_id)
        )
        await session.commit()
    assert error(await send(env, None, "GET", _preview(token))) == (404, "not_found")
    assert error(await send(env, w.tok("usr2"), "POST", _accept(token))) == (404, "not_found")


async def test_039_ba_member_can_manage_invite(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    created = await send(env, w.tok("ba2"), "POST", _invite(w.project_id))
    assert created.status_code == 200, created.text
    status = await send(env, w.tok("ba2"), "GET", _invite(w.project_id))
    assert status.status_code == 200 and status.json()["active"] is True
    assert "token" not in status.json()


async def test_039_get_status_has_no_token(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    empty = await send(env, w.tok("ba"), "GET", _invite(w.project_id))
    assert empty.status_code == 200 and empty.json()["active"] is False
    await send(env, w.tok("ba"), "POST", _invite(w.project_id))
    active = await send(env, w.tok("ba"), "GET", _invite(w.project_id))
    assert active.status_code == 200
    assert active.json()["active"] is True
    assert "token" not in active.json()
    assert active.json()["expires_at"] is not None


async def test_039_ta_cannot_manage_invite(api_env: ApiEnv) -> None:
    env = api_env
    w = await make_api_world(env)
    assert error(await send(env, w.tok("ta"), "POST", _invite(w.project_id))) == (403, "forbidden")
    token = (await send(env, w.tok("ba"), "POST", _invite(w.project_id))).json()["token"]
    assert error(await send(env, w.tok("ta"), "POST", _accept(token))) == (403, "forbidden")
