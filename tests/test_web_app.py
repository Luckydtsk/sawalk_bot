from __future__ import annotations

from core.scoring import score_for_answer
from domain.models import Statistics
from tests.conftest import JPEG_BYTES, login


async def test_team_and_admin_login(client):
    team_response = await client.post(
        "/api/auth/login",
        json={"login": "alpha", "password": "plain-pass"},
    )
    assert team_response.status_code == 200
    body = team_response.json()
    assert body["team"]["title"] == "Альфа"
    assert body["team"]["is_admin"] is False

    me = await client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["team"]["login"] == "alpha"
    assert "puzzles" in me.json()

    await client.post("/api/auth/logout")
    admin_response = await client.post(
        "/api/auth/login",
        json={"login": "admin", "password": "admin-pass"},
    )
    assert admin_response.status_code == 200
    assert admin_response.json()["team"]["is_admin"] is True


async def test_role_separation(client):
    await login(client, "alpha", "plain-pass")
    forbidden = await client.get("/api/admin/reviews")
    assert forbidden.status_code == 403

    await client.post("/api/auth/logout")
    await login(client, "admin", "admin-pass")
    blocked = await client.post(
        "/api/puzzles/standart/1/answer",
        files={"photo": ("a.jpg", JPEG_BYTES, "image/jpeg")},
        data={"text": "Пермь"},
    )
    assert blocked.status_code == 403


async def test_submit_answer(client):
    await login(client, "alpha", "plain-pass")
    response = await client.post(
        "/api/puzzles/standart/1/answer",
        files={"photo": ("a.jpg", JPEG_BYTES, "image/jpeg")},
        data={"text": "Пермь"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "pending"
    assert "принят" in response.json()["message"].lower() or "проверк" in response.json()["message"].lower()

    me = await client.get("/api/auth/me")
    card = me.json()["puzzles"]["standart"][0]
    assert card["status"] == "pending"


async def test_reject_duplicate_answer(client):
    await login(client, "alpha", "plain-pass")
    first = await client.post(
        "/api/puzzles/standart/1/answer",
        files={"photo": ("a.jpg", JPEG_BYTES, "image/jpeg")},
        data={"text": "Пермь"},
    )
    assert first.status_code == 200
    second = await client.post(
        "/api/puzzles/standart/1/answer",
        files={"photo": ("b.jpg", JPEG_BYTES, "image/jpeg")},
        data={"text": "Пермь"},
    )
    assert second.status_code == 409


async def test_rejected_answer_cannot_be_resubmitted(client):
    await login(client, "alpha", "plain-pass")
    submitted = await client.post(
        "/api/puzzles/standart/1/answer",
        files={"photo": ("a.jpg", JPEG_BYTES, "image/jpeg")},
        data={"text": "Пермь"},
    )
    statistics_id = submitted.json()["statistics_id"]
    await client.post("/api/auth/logout")

    await login(client, "admin", "admin-pass")
    rejected = await client.post(f"/api/admin/reviews/{statistics_id}/reject")
    assert rejected.status_code == 200
    await client.post("/api/auth/logout")

    await login(client, "alpha", "plain-pass")
    me = await client.get("/api/auth/me")
    card = me.json()["puzzles"]["standart"][0]
    assert card["status"] == "submitted"
    assert card["can_submit"] is False

    again = await client.post(
        "/api/puzzles/standart/1/answer",
        files={"photo": ("b.jpg", JPEG_BYTES, "image/jpeg")},
        data={"text": "Пермь"},
    )
    assert again.status_code == 409



async def test_concurrent_admin_approve(client, session_maker, seed):
    await login(client, "alpha", "plain-pass")
    submitted = await client.post(
        "/api/puzzles/standart/1/answer",
        files={"photo": ("a.jpg", JPEG_BYTES, "image/jpeg")},
        data={"text": "Пермь"},
    )
    statistics_id = submitted.json()["statistics_id"]
    await client.post("/api/auth/logout")

    await login(client, "admin", "admin-pass")
    from httpx import ASGITransport, AsyncClient
    from web.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as second:
        await login(second, "admin2", "admin-pass")
        first, other = await _approve_both(client, second, statistics_id)

    results = [first.json(), other.json()]
    won = [item for item in results if item.get("won") is True]
    lost = [item for item in results if item.get("already_reviewed") is True]
    assert len(won) == 1
    assert len(lost) == 1
    assert lost[0]["reviewed_by"]
    assert lost[0]["verdict"] == "accepted"


async def _approve_both(first_client, second_client, statistics_id: int):
    import asyncio

    return await asyncio.gather(
        first_client.post(f"/api/admin/reviews/{statistics_id}/approve"),
        second_client.post(f"/api/admin/reviews/{statistics_id}/approve"),
    )


async def test_scoring_with_hint():
    with_hint = Statistics(
        id=1,
        team_id=1,
        puzzle_number=1,
        is_true=True,
        is_hint=True,
        is_contributor=False,
        is_graffiti=False,
        is_checked=True,
        is_bereal=False,
    )
    partner = Statistics(
        id=2,
        team_id=1,
        puzzle_number=1,
        is_true=True,
        is_hint=True,
        is_contributor=True,
        is_graffiti=False,
        is_checked=True,
        is_bereal=False,
    )
    bereal = Statistics(
        id=3,
        team_id=1,
        puzzle_number=1,
        is_true=True,
        is_hint=False,
        is_contributor=False,
        is_graffiti=False,
        is_checked=True,
        is_bereal=True,
    )
    pending = Statistics(
        id=4,
        team_id=1,
        puzzle_number=2,
        is_true=False,
        is_hint=False,
        is_contributor=False,
        is_graffiti=False,
        is_checked=False,
        is_bereal=False,
    )
    assert score_for_answer(with_hint, 10) == 5
    assert score_for_answer(partner, 5) == 5
    assert score_for_answer(bereal, 99) == 1
    assert score_for_answer(pending, 10) == 0


async def test_no_double_count_for_same_puzzle():
    from core.scoring import build_team_score
    from domain.models import Puzzle

    stats = [
        Statistics(
            id=1,
            team_id=1,
            puzzle_number=1,
            is_true=True,
            is_hint=False,
            is_contributor=False,
            is_graffiti=False,
            is_checked=True,
            is_bereal=False,
        ),
        Statistics(
            id=2,
            team_id=1,
            puzzle_number=1,
            is_true=True,
            is_hint=False,
            is_contributor=False,
            is_graffiti=False,
            is_checked=True,
            is_bereal=False,
        ),
    ]
    puzzles = [
        Puzzle(
            text="x",
            answer="y",
            hint_text="",
            puzzle_number=1,
            is_hint_contains_photo=False,
            is_hint_contains_text=False,
            is_contributor=False,
            is_graffiti=False,
            is_bereal=False,
            weight=10,
        )
    ]
    score = build_team_score(1, "Альфа", "alpha", stats, puzzles)
    assert score.total == 10


async def test_bereal_timeout(client):
    await login(client, "admin", "admin-pass")
    created = await client.post(
        "/api/admin/bereal",
        files={"photo": ("ref.jpg", JPEG_BYTES, "image/jpeg")},
        data={"condition": "Снимите у фонтана", "duration_seconds": 30},
    )
    assert created.status_code == 200, created.text
    round_id = created.json()["round_id"]

    from datetime import datetime, timedelta, timezone
    from web.deps import session_factory

    async with session_factory() as session:
        from domain.models import BerealRound

        round_ = await session.get(BerealRound, round_id)
        round_.ends_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        await session.commit()

    await client.post("/api/auth/logout")
    await login(client, "alpha", "plain-pass")
    response = await client.post(
        "/api/bereal/answer",
        files={"photo": ("b.jpg", JPEG_BYTES, "image/jpeg")},
    )
    assert response.status_code in {400, 422}


async def test_reject_invalid_file_type(client):
    await login(client, "alpha", "plain-pass")
    response = await client.post(
        "/api/puzzles/standart/1/answer",
        files={"photo": ("virus.exe", b"MZ not an image", "application/octet-stream")},
        data={"text": "Пермь"},
    )
    assert response.status_code == 422
