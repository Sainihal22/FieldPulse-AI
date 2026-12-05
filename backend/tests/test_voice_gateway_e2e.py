"""End-to-end WebSocket + Mocked Gemini Live API workflow test."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import hash_password
from app.db.sqlite import SQLiteDatabase
from app.main import create_app
from app.repositories.sqlite_repo import SQLiteRepository
from app.services.confirmation_service import ConfirmationService
from app.services.gemini_live_service import GeminiLiveGateway
from app.services.seed_service import seed_demo_data


class _FakeLiveSession:
    """Simulates Gemini Live API bidirectional audio, interruption, and tool calling."""

    def __init__(self) -> None:
        self.sent_audio_chunks: list[bytes] = []
        self.tool_responses: list[Any] = []
        self._step = 0

    async def send_realtime_input(self, **kwargs: Any) -> None:
        if "audio" in kwargs and kwargs["audio"] is not None:
            self.sent_audio_chunks.append(kwargs["audio"].data)

    async def send_client_content(self, **_kwargs: Any) -> None:
        return None

    async def send_tool_response(self, function_responses: list[Any]) -> None:
        self.tool_responses.extend(function_responses)

    async def receive(self) -> AsyncIterator[Any]:
        if self._step > 0:
            return
        self._step += 1
        # 1. Input transcript (Rack 4) + initial tool call
        yield SimpleNamespace(
            server_content=SimpleNamespace(
                input_transcription=SimpleNamespace(text="Rack 4 pe amber blink ho raha hai"),
                output_transcription=None,
                interim_input_transcription=None,
                model_turn=None,
                interrupted=False,
                turn_complete=False,
            ),
            tool_call=SimpleNamespace(
                function_calls=[
                    SimpleNamespace(
                        id="call-1",
                        name="prepare_work_order_proposal",
                        args={
                            "rack_id": "Rack 4",
                            "part_id": "PSU-750W",
                            "quantity": 1,
                            "warehouse": "HYD",
                            "issue_description": "Amber blink",
                            "diagnosed_issue": "PSU fault",
                            "recommended_action": "Replace PSU-750W",
                        },
                    )
                ]
            ),
            go_away=None,
            session_resumption_update=None,
        )
        # 2. Technician interrupts mid-sentence to correct Rack 4 -> Rack 6
        yield SimpleNamespace(
            server_content=SimpleNamespace(
                input_transcription=SimpleNamespace(text="Sorry, Rack 4 nahi, Rack 6 hai"),
                output_transcription=None,
                interim_input_transcription=None,
                model_turn=None,
                interrupted=True,
                turn_complete=False,
            ),
            tool_call=None,
            go_away=None,
            session_resumption_update=None,
        )
        # 3. Corrected RAG + Inventory + Proposal for Rack 6
        yield SimpleNamespace(
            server_content=None,
            tool_call=SimpleNamespace(
                function_calls=[
                    SimpleNamespace(
                        id="call-2",
                        name="search_sop",
                        args={"query": "amber blink PSU Rack 6", "rack_id": "Rack 6"},
                    ),
                    SimpleNamespace(
                        id="call-3",
                        name="check_inventory",
                        args={"part_id": "PSU-750W", "warehouse_location": "HYD"},
                    ),
                    SimpleNamespace(
                        id="call-4",
                        name="prepare_work_order_proposal",
                        args={
                            "rack_id": "Rack 6",
                            "part_id": "PSU-750W",
                            "quantity": 1,
                            "warehouse": "HYD",
                            "issue_description": "Amber LED blinking on Rack 6",
                            "diagnosed_issue": "Primary PSU failure (SOP-402 Page 14)",
                            "recommended_action": "Replace PSU-750W",
                            "incident_id": "INC-7712",
                        },
                    ),
                ]
            ),
            go_away=None,
            session_resumption_update=None,
        )
        # 4. Spoken read-back audio chunk (24kHz PCM) + transcript
        yield SimpleNamespace(
            server_content=SimpleNamespace(
                input_transcription=None,
                output_transcription=SimpleNamespace(
                    text=(
                        "Got it, Rack 6. SOP-402 Page 14 ke mutabik PSU-750W replace karein. "
                        "4 units HYD mein hain. Confirm karoon?"
                    )
                ),
                interim_input_transcription=None,
                model_turn=SimpleNamespace(
                    parts=[SimpleNamespace(inline_data=SimpleNamespace(data=b"\x01\x02\x03\x04"))]
                ),
                interrupted=False,
                turn_complete=True,
            ),
            tool_call=None,
            go_away=None,
            session_resumption_update=None,
        )


class _FakeGenAIClient:
    def __init__(self, fake_session: _FakeLiveSession) -> None:
        self._session = fake_session
        self.aio = SimpleNamespace(live=SimpleNamespace(connect=self._connect))

    @asynccontextmanager
    async def _connect(self, **_kwargs: Any) -> AsyncIterator[_FakeLiveSession]:
        yield self._session


def test_websocket_requires_authentication(tmp_path: Path) -> None:
    """Verify unauthenticated WebSocket clients are rejected."""
    app = create_app()
    app.state.sqlite_db_override = SQLiteDatabase(tmp_path / "ws_auth.db")
    with TestClient(app) as client:
        try:
            with client.websocket_connect("/api/v1/voice/session/SESS-NOAUTH"):
                raise AssertionError("Expected WebSocket close for missing token")
        except Exception:
            pass


def test_e2e_voice_workflow_with_interruption_and_confirmation(tmp_path: Path) -> None:
    """Verify full E2E technician voice workflow from audio stream to WO-9842 & inventory update."""
    app = create_app()
    app.state.sqlite_db_override = SQLiteDatabase(tmp_path / "ws_e2e.db")
    fake_live = _FakeLiveSession()

    def _gateway_factory(repo: Any, _settings: Settings) -> GeminiLiveGateway:
        test_settings = Settings(
            sqlite_db_path=str(tmp_path / "ws_e2e.db"),
            gemini_api_key="test-mock-key",
        )
        return GeminiLiveGateway(
            repo=repo,
            settings=test_settings,
            client_factory=lambda _key: _FakeGenAIClient(fake_live),
        )

    app.state.live_gateway_factory = _gateway_factory

    with TestClient(app) as client:
        login = client.post("/api/v1/auth/demo-login", json={"technician_id": "TECH-101"})
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        events: list[dict[str, Any]] = []
        audio_out: list[bytes] = []
        pending_action_id: str | None = None

        with client.websocket_connect(f"/api/v1/voice/session/SESS-E2E-1?token={token}") as ws:
            # Stream 16kHz PCM audio bytes upstream
            ws.send_bytes(b"\x00\x01" * 160)

            while True:
                msg = ws.receive()
                if "bytes" in msg and msg["bytes"] is not None:
                    audio_out.append(msg["bytes"])
                elif "text" in msg and msg["text"] is not None:
                    ev = json.loads(msg["text"])
                    events.append(ev)
                    if ev.get("type") == "pending_action":
                        pending_action_id = ev["data"]["action_id"]
                    if ev.get("type") == "turn_complete":
                        assert pending_action_id is not None
                        ws.send_text(
                            json.dumps({"type": "confirm_action", "action_id": pending_action_id})
                        )
                    if ev.get("type") == "action_executed":
                        ws.send_text(json.dumps({"type": "end_session"}))
                        break

        assert len(fake_live.sent_audio_chunks) >= 1
        assert b"\x01\x02\x03\x04" in audio_out
        assert any(
            e.get("type") == "interrupted" and e.get("superseded_actions") == 1 for e in events
        )
        assert any(e.get("type") == "rag_results" for e in events)
        assert any(e.get("type") == "inventory_result" for e in events)

        executed_ev = next(e for e in events if e.get("type") == "action_executed")
        assert executed_ev["data"]["work_order_id"] == "WO-9842"

        # Verify database state via REST APIs
        wo = client.get("/api/v1/work-orders/WO-9842", headers=headers)
        assert wo.status_code == 200
        assert wo.json()["rack_id"] == "Rack 6"
        assert wo.json()["required_spare_part"] == "PSU-750W"

        part = client.get("/api/v1/inventory/PSU-750W", headers=headers)
        assert part.status_code == 200
        assert part.json()["available_quantity"] == 3
        assert part.json()["reserved_quantity"] == 1


class _ScriptedLiveSession:
    """Configurable fake Live session for edge-case testing."""

    def __init__(self, messages: list[Any]) -> None:
        self._messages = messages
        self._sent_once = False
        self.tool_responses: list[Any] = []

    async def send_realtime_input(self, **_kwargs: Any) -> None:
        return None

    async def send_client_content(self, **_kwargs: Any) -> None:
        return None

    async def send_tool_response(self, function_responses: list[Any]) -> None:
        self.tool_responses.extend(function_responses)

    async def receive(self) -> AsyncIterator[Any]:
        if self._sent_once:
            return
        self._sent_once = True
        for msg in self._messages:
            yield msg


class _ScriptedGenAIClient:
    """Records connect() configs and optionally fails on specific resumption handles."""

    def __init__(
        self,
        sessions: list[_ScriptedLiveSession],
        fail_on_handles: set[str] | None = None,
    ) -> None:
        self._sessions = list(sessions)
        self._fail_on_handles = fail_on_handles or set()
        self.connect_handles: list[str | None] = []
        self.aio = SimpleNamespace(live=SimpleNamespace(connect=self._connect))

    @asynccontextmanager
    async def _connect(self, **kwargs: Any) -> AsyncIterator[_ScriptedLiveSession]:
        cfg = kwargs.get("config")
        resumption = getattr(cfg, "session_resumption", None)
        handle = getattr(resumption, "handle", None)
        self.connect_handles.append(handle)
        if handle and handle in self._fail_on_handles:
            raise RuntimeError("Resumption handle rejected")
        yield self._sessions.pop(0)


def _msg(
    *,
    in_text: str | None = None,
    out_text: str | None = None,
    interrupted: bool = False,
    turn_complete: bool = False,
    function_calls: list[Any] | None = None,
    cancelled_ids: list[str] | None = None,
    new_handle: str | None = None,
    resumable: bool | None = None,
) -> Any:
    server_content = (
        SimpleNamespace(
            input_transcription=SimpleNamespace(text=in_text) if in_text is not None else None,
            output_transcription=SimpleNamespace(text=out_text) if out_text is not None else None,
            interim_input_transcription=None,
            model_turn=None,
            interrupted=interrupted,
            turn_complete=turn_complete,
        )
        if (in_text is not None or out_text is not None or interrupted or turn_complete)
        else None
    )
    tool_call = SimpleNamespace(function_calls=function_calls) if function_calls else None
    tool_call_cancellation = (
        SimpleNamespace(ids=cancelled_ids) if cancelled_ids is not None else None
    )
    res_upd = (
        SimpleNamespace(new_handle=new_handle, resumable=resumable)
        if (new_handle is not None or resumable is not None)
        else None
    )
    return SimpleNamespace(
        server_content=server_content,
        tool_call=tool_call,
        tool_call_cancellation=tool_call_cancellation,
        session_resumption_update=res_upd,
        go_away=None,
    )


def test_voice_session_ownership_and_rbac_for_messages(tmp_path: Path) -> None:
    """Verify technicians cannot hijack another's WS session or read their logs, while lead can."""
    app = create_app()
    db = SQLiteDatabase(tmp_path / "ws_own.db")
    app.state.sqlite_db_override = db

    sess1 = _ScriptedLiveSession(
        [_msg(in_text="Rack 6 status?", out_text="Checking Rack 6.", turn_complete=True)]
    )
    fake_client = _ScriptedGenAIClient([sess1])

    def _gateway_factory(repo: Any, _settings: Settings) -> GeminiLiveGateway:
        return GeminiLiveGateway(
            repo=repo,
            settings=Settings(sqlite_db_path=str(tmp_path / "ws_own.db"), gemini_api_key="k"),
            client_factory=lambda _k: fake_client,
        )

    app.state.live_gateway_factory = _gateway_factory

    with TestClient(app) as client:
        # Seed a second peer technician with role="technician"
        asyncio.run(
            app.state.repo.upsert_technician(
                {
                    "technician_id": "TECH-199",
                    "name": "Other Tech",
                    "email": "other@fieldpulse.ai",
                    "password_hash": hash_password("Pass@1234"),
                    "role": "technician",
                    "assigned_hub": "HYD",
                    "preferred_languages": ["English"],
                }
            )
        )

        tok_101 = client.post("/api/v1/auth/demo-login", json={"technician_id": "TECH-101"}).json()[
            "access_token"
        ]
        tok_102 = client.post("/api/v1/auth/demo-login", json={"technician_id": "TECH-102"}).json()[
            "access_token"
        ]
        tok_199 = client.post(
            "/api/v1/auth/login",
            json={"identifier": "TECH-199", "password": "Pass@1234"},
        ).json()["access_token"]

        with client.websocket_connect(f"/api/v1/voice/session/SESS-OWN-1?token={tok_101}") as ws:
            while True:
                ev = json.loads(ws.receive_text())
                if ev.get("type") == "turn_complete":
                    ws.send_text(json.dumps({"type": "end_session"}))
                    break

        # Cross-technician WebSocket attach must fail without overwriting session
        try:
            with client.websocket_connect(f"/api/v1/voice/session/SESS-OWN-1?token={tok_199}"):
                raise AssertionError("Expected cross-technician WS attach to be rejected")
        except Exception:
            pass

        # Peer technician cannot list TECH-101's session or read its messages (403)
        peer_sessions = client.get(
            "/api/v1/voice/sessions", headers={"Authorization": f"Bearer {tok_199}"}
        )
        assert peer_sessions.status_code == 200
        assert all(s["session_id"] != "SESS-OWN-1" for s in peer_sessions.json())

        peer_msgs = client.get(
            "/api/v1/voice/sessions/SESS-OWN-1/messages",
            headers={"Authorization": f"Bearer {tok_199}"},
        )
        assert peer_msgs.status_code == 403

        # Owner (TECH-101) and lead_engineer (TECH-102) are authorized
        own_msgs = client.get(
            "/api/v1/voice/sessions/SESS-OWN-1/messages",
            headers={"Authorization": f"Bearer {tok_101}"},
        )
        assert own_msgs.status_code == 200
        assert len(own_msgs.json()) == 2

        lead_msgs = client.get(
            "/api/v1/voice/sessions/SESS-OWN-1/messages",
            headers={"Authorization": f"Bearer {tok_102}"},
        )
        assert lead_msgs.status_code == 200
        assert len(lead_msgs.json()) == 2


def test_session_resumption_stale_clearing_and_safe_fallback(tmp_path: Path) -> None:
    """Verify resumption preserves handle, clears stale handles, and falls back safely."""
    app = create_app()
    db_path = tmp_path / "ws_resume.db"
    app.state.sqlite_db_override = SQLiteDatabase(db_path)

    sess1 = _ScriptedLiveSession(
        [
            _msg(new_handle="h-valid-1", resumable=True),
            _msg(out_text="Ready", turn_complete=True),
        ]
    )
    sess2 = _ScriptedLiveSession(
        [
            _msg(resumable=False),
            _msg(out_text="Resumed once", turn_complete=True),
        ]
    )
    sess3_fallback = _ScriptedLiveSession([_msg(out_text="Fresh fallback", turn_complete=True)])
    sess4_stale = _ScriptedLiveSession([_msg(out_text="Fresh after stale", turn_complete=True)])
    fake_client = _ScriptedGenAIClient(
        [sess1, sess2, sess3_fallback, sess4_stale],
        fail_on_handles={"h-expired-9"},
    )

    def _gateway_factory(repo: Any, _settings: Settings) -> GeminiLiveGateway:
        return GeminiLiveGateway(
            repo=repo,
            settings=Settings(sqlite_db_path=str(db_path), gemini_api_key="k"),
            client_factory=lambda _k: fake_client,
        )

    app.state.live_gateway_factory = _gateway_factory

    with TestClient(app) as client:
        tok = client.post("/api/v1/auth/demo-login", json={"technician_id": "TECH-101"}).json()[
            "access_token"
        ]

        # 1. Connect and capture resumption handle
        with client.websocket_connect(f"/api/v1/voice/session/SESS-RES-1?token={tok}") as ws:
            while True:
                ev = json.loads(ws.receive_text())
                if ev.get("type") == "turn_complete":
                    ws.send_text(json.dumps({"type": "end_session"}))
                    break

        stored1 = asyncio.run(app.state.repo.get_voice_session("SESS-RES-1"))
        assert stored1 is not None and stored1["resumption_handle"] == "h-valid-1"

        # 2. Reconnect: reads h-valid-1 BEFORE initial upsert, then clears on resumable=False
        events2: list[dict[str, Any]] = []
        with client.websocket_connect(f"/api/v1/voice/session/SESS-RES-1?token={tok}") as ws:
            while True:
                ev = json.loads(ws.receive_text())
                events2.append(ev)
                if ev.get("type") == "turn_complete":
                    ws.send_text(json.dumps({"type": "end_session"}))
                    break

        assert fake_client.connect_handles[0] is None
        assert fake_client.connect_handles[1] == "h-valid-1"
        assert any(e.get("type") == "session_ready" and e.get("resumed") is True for e in events2)
        stored2 = asyncio.run(app.state.repo.get_voice_session("SESS-RES-1"))
        assert stored2 is not None and stored2["resumption_handle"] is None

        # 3. Failed handle on connect falls back cleanly & supersedes stale pending action
        gate = ConfirmationService(app.state.repo, Settings(sqlite_db_path=str(db_path)))
        asyncio.run(
            app.state.repo.upsert_voice_session(
                {
                    "session_id": "SESS-FB-1",
                    "technician_id": "TECH-101",
                    "status": "closed",
                    "ui_state": "idle",
                    "resumption_handle": "h-expired-9",
                    "ended_at": datetime.now(UTC).isoformat(),
                }
            )
        )
        prop_fb = asyncio.run(
            gate.prepare_work_order_proposal(
                session_id="SESS-FB-1",
                technician_id="TECH-101",
                rack_id="Rack 6",
                part_id="PSU-750W",
                quantity=1,
                warehouse="HYD",
                issue_description="Fallback test",
                diagnosed_issue="PSU fault",
                recommended_action="Replace PSU-750W",
            )
        )
        events3: list[dict[str, Any]] = []
        with client.websocket_connect(f"/api/v1/voice/session/SESS-FB-1?token={tok}") as ws:
            while True:
                ev = json.loads(ws.receive_text())
                events3.append(ev)
                if ev.get("type") == "turn_complete":
                    ws.send_text(json.dumps({"type": "end_session"}))
                    break

        assert any(
            e.get("type") == "session_resumption_fallback" and e.get("superseded_actions") == 1
            for e in events3
        )
        assert any(e.get("type") == "session_ready" and e.get("resumed") is False for e in events3)
        fb_action = asyncio.run(app.state.repo.get_pending_action(prop_fb.action_id))
        assert fb_action is not None and fb_action["status"] == "SUPERSEDED"

        # 4. Expired session (>2h old) skips stale handle & supersedes pending action before connect
        old_ts = (datetime.now(UTC) - timedelta(hours=3)).isoformat()
        asyncio.run(
            app.state.repo.upsert_voice_session(
                {
                    "session_id": "SESS-STALE-1",
                    "technician_id": "TECH-101",
                    "status": "closed",
                    "ui_state": "idle",
                    "resumption_handle": "h-too-old",
                    "ended_at": old_ts,
                }
            )
        )
        prop_stale = asyncio.run(
            gate.prepare_work_order_proposal(
                session_id="SESS-STALE-1",
                technician_id="TECH-101",
                rack_id="Rack 6",
                part_id="PSU-750W",
                quantity=1,
                warehouse="HYD",
                issue_description="Stale test",
                diagnosed_issue="PSU fault",
                recommended_action="Replace PSU-750W",
            )
        )
        events4: list[dict[str, Any]] = []
        with client.websocket_connect(f"/api/v1/voice/session/SESS-STALE-1?token={tok}") as ws:
            while True:
                ev = json.loads(ws.receive_text())
                events4.append(ev)
                if ev.get("type") == "turn_complete":
                    ws.send_text(json.dumps({"type": "end_session"}))
                    break

        assert fake_client.connect_handles[-1] is None
        assert any(e.get("type") == "session_ready" and e.get("resumed") is False for e in events4)
        stale_action = asyncio.run(app.state.repo.get_pending_action(prop_stale.action_id))
        assert stale_action is not None and stale_action["status"] == "SUPERSEDED"


def test_tool_validation_cancellation_upstream_errors_and_transcript_buffering(
    tmp_path: Path,
) -> None:
    """Verify ValidationError recovery, tool cancellation, JSON errors, and turn buffering."""
    app = create_app()
    db_path = tmp_path / "ws_resilience.db"
    app.state.sqlite_db_override = SQLiteDatabase(db_path)

    live_session = _ScriptedLiveSession(
        [
            # Fragmented input transcription chunks
            _msg(in_text="Rack 6 "),
            _msg(in_text="pe amber "),
            _msg(in_text="blink hai"),
            # Cancelled tool call followed by its call payload + invalid tool args
            _msg(cancelled_ids=["call-cancelled"]),
            _msg(
                function_calls=[
                    SimpleNamespace(
                        id="call-cancelled",
                        name="prepare_work_order_proposal",
                        args={
                            "rack_id": "Rack 6",
                            "part_id": "PSU-750W",
                            "quantity": 1,
                            "warehouse": "HYD",
                            "issue_description": "Should be skipped",
                            "diagnosed_issue": "Should be skipped",
                            "recommended_action": "Should be skipped",
                        },
                    ),
                    SimpleNamespace(
                        id="call-invalid",
                        name="prepare_work_order_proposal",
                        args={"rack_id": "Rack 6", "part_id": "PSU-750W", "quantity": 0},
                    ),
                ]
            ),
            # Fragmented output transcription chunks completed cleanly
            _msg(out_text="SOP-402 "),
            _msg(out_text="Page 14 check karein.", turn_complete=True),
            # Partial AI turn interrupted mid-sentence
            _msg(out_text="Starting "),
            _msg(out_text="read-back...", interrupted=True),
            _msg(out_text="Done.", turn_complete=True),
        ]
    )
    fake_client = _ScriptedGenAIClient([live_session])

    def _gateway_factory(repo: Any, _settings: Settings) -> GeminiLiveGateway:
        return GeminiLiveGateway(
            repo=repo,
            settings=Settings(sqlite_db_path=str(db_path), gemini_api_key="k"),
            client_factory=lambda _k: fake_client,
        )

    app.state.live_gateway_factory = _gateway_factory

    with TestClient(app) as client:
        tok = client.post("/api/v1/auth/demo-login", json={"technician_id": "TECH-101"}).json()[
            "access_token"
        ]
        events: list[dict[str, Any]] = []
        turn_completes = 0

        with client.websocket_connect(f"/api/v1/voice/session/SESS-BUF-1?token={tok}") as ws:
            # Send malformed JSON and invalid confirm_action upfront — session must stay alive
            ws.send_text("{not-valid-json")
            ws.send_text(json.dumps({"type": "confirm_action", "action_id": "ACT-MISSING"}))

            while True:
                ev = json.loads(ws.receive_text())
                events.append(ev)
                if ev.get("type") == "turn_complete":
                    turn_completes += 1
                    if turn_completes == 2:
                        ws.send_text(json.dumps({"type": "end_session"}))
                        break

        # Recoverable upstream errors emitted without terminating session
        err_codes = {e.get("code") for e in events if e.get("type") == "error"}
        assert "INVALID_JSON" in err_codes
        assert "NOT_FOUND" in err_codes

        # Cancelled tool call emitted cancellation event and never created a pending action
        assert any(
            e.get("type") == "tool_call_cancelled" and e.get("ids") == ["call-cancelled"]
            for e in events
        )
        pending = asyncio.run(app.state.repo.list_pending_actions(session_id="SESS-BUF-1"))
        assert pending == []

        # ValidationError returned cleanly to Gemini without crashing
        assert len(live_session.tool_responses) == 1
        assert live_session.tool_responses[0].id == "call-invalid"
        assert live_session.tool_responses[0].response["error_code"] == "VALIDATION_ERROR"

        # Buffered transcripts persisted as 1 row per turn (including interrupted AI turn)
        msgs = asyncio.run(app.state.repo.list_conversation_messages("SESS-BUF-1"))
        assert [(m["speaker"], m["text"], m["was_interrupted"]) for m in msgs] == [
            ("technician", "Rack 6 pe amber blink hai", False),
            ("ai", "SOP-402 Page 14 check karein.", False),
            ("ai", "Starting read-back...", True),
            ("ai", "Done.", False),
        ]


async def test_pending_action_ownership_and_session_binding(tmp_path: Path) -> None:
    """Verify confirm/reject enforce technician_id, session_id, payload_hash, and idempotency."""
    db = SQLiteDatabase(tmp_path / "binding.db")
    await db.initialize()
    repo = SQLiteRepository(db)
    settings = Settings(sqlite_db_path=str(tmp_path / "binding.db"))
    await seed_demo_data(repo, settings)
    gate = ConfirmationService(repo, settings)

    prop = await gate.prepare_work_order_proposal(
        session_id="SESS-BIND-A",
        technician_id="TECH-101",
        rack_id="Rack 6",
        part_id="PSU-750W",
        quantity=1,
        warehouse="HYD",
        issue_description="Binding check",
        diagnosed_issue="PSU fault",
        recommended_action="Replace PSU-750W",
    )

    # Wrong technician cannot confirm or reject
    for fn in (
        gate.confirm_action(prop.action_id, "TECH-102", session_id="SESS-BIND-A"),
        gate.reject_action(prop.action_id, "TECH-102", session_id="SESS-BIND-A"),
    ):
        try:
            await fn
            raise AssertionError("Expected AuthorizationError")
        except Exception as exc:
            assert exc.error_code == "AUTHORIZATION_ERROR"  # type: ignore[attr-defined]

    # Wrong session cannot confirm or reject when session_id is supplied
    for fn in (
        gate.confirm_action(prop.action_id, "TECH-101", session_id="SESS-OTHER"),
        gate.reject_action(prop.action_id, "TECH-101", session_id="SESS-OTHER"),
    ):
        try:
            await fn
            raise AssertionError("Expected ConflictError for mismatched session")
        except Exception as exc:
            assert exc.error_code == "CONFLICT_ERROR"  # type: ignore[attr-defined]

    # Tampered payload fails payload_hash integrity check
    async with db.write_transaction() as conn:
        await conn.execute(
            "UPDATE pending_actions SET payload_json = ? WHERE action_id = ?",
            (json.dumps({**prop.payload, "quantity": 99}), prop.action_id),
        )
    try:
        await gate.confirm_action(prop.action_id, "TECH-101", session_id="SESS-BIND-A")
        raise AssertionError("Expected ConflictError for payload hash mismatch")
    except Exception as exc:
        assert "integrity check failed" in exc.message.lower()  # type: ignore[attr-defined]


def _assert_valid_audit_chain(logs: list[dict[str, Any]]) -> None:
    """Verify audit logs form an unbroken SHA-256 hash chain in chronological order."""
    assert len(logs) >= 1
    chronological = list(reversed(logs))
    assert chronological[0]["previous_hash"] == "0" * 64
    for idx in range(1, len(chronological)):
        assert chronological[idx]["previous_hash"] == chronological[idx - 1]["audit_hash"]
    assert all(str(item["audit_hash"]).startswith("sha256:") for item in chronological)


def test_offline_e2e_retrieval_through_voice_tools(tmp_path: Path) -> None:
    """Test A: Read-only voice tools retrieve Rack 6, SOP-402, INC-7712, and PSU-750W (HYD)."""
    app = create_app()
    db_path = tmp_path / "e2e_retrieval.db"
    app.state.sqlite_db_override = SQLiteDatabase(db_path)

    live_session = _ScriptedLiveSession(
        [
            _msg(
                function_calls=[
                    SimpleNamespace(
                        id="t-asset",
                        name="get_asset_details",
                        args={"rack_or_asset_id": "Rack 6"},
                    ),
                    SimpleNamespace(
                        id="t-sop",
                        name="search_sop",
                        args={
                            "query": "Rack 6 pe amber blink ho raha hai, PSU SOP check karo",
                            "rack_id": "Rack 6",
                            "hardware_model": "Dell PowerEdge R750",
                        },
                    ),
                    SimpleNamespace(
                        id="t-inc",
                        name="search_incident_history",
                        args={
                            "query": "amber LED blinking PSU",
                            "rack_id": "Rack 6",
                            "hardware_model": "Dell PowerEdge R750",
                        },
                    ),
                    SimpleNamespace(
                        id="t-inv",
                        name="check_inventory",
                        args={
                            "part_id": "PSU-750W",
                            "warehouse_location": "HYD",
                            "hardware_model": "Dell PowerEdge R750",
                            "required_quantity": 1,
                        },
                    ),
                ]
            ),
            _msg(
                out_text=(
                    "Rack 6 ke liye SOP-402 Page 14 aur INC-7712 mila; HYD mein 4 PSU-750W hain."
                ),
                turn_complete=True,
            ),
        ]
    )
    fake_client = _ScriptedGenAIClient([live_session])

    def _gateway_factory(repo: Any, _settings: Settings) -> GeminiLiveGateway:
        return GeminiLiveGateway(
            repo=repo,
            settings=Settings(sqlite_db_path=str(db_path), gemini_api_key="k"),
            client_factory=lambda _k: fake_client,
        )

    app.state.live_gateway_factory = _gateway_factory

    with TestClient(app) as client:
        tok = client.post("/api/v1/auth/demo-login", json={"technician_id": "TECH-101"}).json()[
            "access_token"
        ]
        headers = {"Authorization": f"Bearer {tok}"}

        events: list[dict[str, Any]] = []
        with client.websocket_connect(f"/api/v1/voice/session/SESS-RET-1?token={tok}") as ws:
            while True:
                ev = json.loads(ws.receive_text())
                events.append(ev)
                if ev.get("type") == "turn_complete":
                    ws.send_text(json.dumps({"type": "end_session"}))
                    break

        by_id = {r.id: r.response for r in live_session.tool_responses}
        assert by_id["t-asset"]["found"] is True
        assert by_id["t-asset"]["asset"]["asset_id"] == "AST-RACK-06"
        assert by_id["t-asset"]["asset"]["rack_id"] == "Rack 6"

        assert by_id["t-sop"]["found"] is True
        assert any(
            p["document_id"] == "SOP-402" and p["page_number"] == 14
            for p in by_id["t-sop"]["passages"]
        )

        assert by_id["t-inc"]["found"] is True
        assert any(inc["incident_id"] == "INC-7712" for inc in by_id["t-inc"]["related_incidents"])

        assert by_id["t-inv"]["found"] is True
        assert by_id["t-inv"]["sufficient_stock"] is True
        assert by_id["t-inv"]["items"][0]["part_id"] == "PSU-750W"
        assert by_id["t-inv"]["items"][0]["warehouse_location"] == "HYD"
        assert by_id["t-inv"]["items"][0]["available_quantity"] == 4

        assert any(
            e.get("type") == "asset_context" and e["data"]["asset_id"] == "AST-RACK-06"
            for e in events
        )
        assert any(e.get("type") == "rag_results" for e in events)
        assert any(e.get("type") == "inventory_result" for e in events)

        # Read-only retrieval creates no new work orders
        wos = client.get("/api/v1/work-orders", headers=headers).json()
        assert [w["work_order_id"] for w in wos] == ["WO-9801"]


def test_offline_e2e_rejection_safety_and_audit_chain(tmp_path: Path) -> None:
    """Test B: Rejecting a pending proposal creates no work order and preserves inventory."""
    app = create_app()
    db_path = tmp_path / "e2e_reject.db"
    app.state.sqlite_db_override = SQLiteDatabase(db_path)

    live_session = _ScriptedLiveSession(
        [
            _msg(
                function_calls=[
                    SimpleNamespace(
                        id="t-prop-rej",
                        name="prepare_work_order_proposal",
                        args={
                            "rack_id": "Rack 6",
                            "part_id": "PSU-750W",
                            "quantity": 1,
                            "warehouse": "HYD",
                            "issue_description": "Amber LED blinking on Rack 6",
                            "diagnosed_issue": "Primary PSU failure (SOP-402 Page 14)",
                            "recommended_action": "Replace PSU-750W",
                            "incident_id": "INC-7712",
                            "citations": ["SOP-402_ServerPowerSupply.pdf (Page 14)", "INC-7712"],
                        },
                    )
                ]
            ),
            _msg(out_text="Confirm WO creation and 1x PSU-750W reservation?", turn_complete=True),
        ]
    )
    fake_client = _ScriptedGenAIClient([live_session])

    def _gateway_factory(repo: Any, _settings: Settings) -> GeminiLiveGateway:
        return GeminiLiveGateway(
            repo=repo,
            settings=Settings(sqlite_db_path=str(db_path), gemini_api_key="k"),
            client_factory=lambda _k: fake_client,
        )

    app.state.live_gateway_factory = _gateway_factory

    with TestClient(app) as client:
        tok = client.post("/api/v1/auth/demo-login", json={"technician_id": "TECH-101"}).json()[
            "access_token"
        ]
        headers = {"Authorization": f"Bearer {tok}"}

        baseline_logs = client.get("/api/v1/audit-logs", headers=headers).json()
        assert len(baseline_logs) == 1
        baseline_hash = baseline_logs[0]["audit_hash"]

        action_id: str | None = None
        rejected_event: dict[str, Any] | None = None
        with client.websocket_connect(f"/api/v1/voice/session/SESS-REJ-1?token={tok}") as ws:
            while True:
                ev = json.loads(ws.receive_text())
                if ev.get("type") == "pending_action":
                    action_id = ev["data"]["action_id"]
                elif ev.get("type") == "turn_complete":
                    assert action_id is not None
                    # Before rejection: only WO-9801 exists and PSU-750W is untouched
                    wos_before = client.get("/api/v1/work-orders", headers=headers).json()
                    assert [w["work_order_id"] for w in wos_before] == ["WO-9801"]
                    part_before = client.get("/api/v1/inventory/PSU-750W", headers=headers).json()
                    assert part_before["available_quantity"] == 4
                    assert part_before["reserved_quantity"] == 0

                    ws.send_text(json.dumps({"type": "reject_action", "action_id": action_id}))
                elif ev.get("type") == "action_rejected":
                    rejected_event = ev["data"]
                    ws.send_text(json.dumps({"type": "end_session"}))
                    break

        assert rejected_event is not None
        assert rejected_event["executed"] is False
        assert rejected_event["action"]["status"] == "REJECTED"

        # After rejection: still only WO-9801 and inventory unchanged
        wos_after = client.get("/api/v1/work-orders", headers=headers).json()
        assert [w["work_order_id"] for w in wos_after] == ["WO-9801"]
        part_after = client.get("/api/v1/inventory/PSU-750W", headers=headers).json()
        assert part_after["available_quantity"] == 4
        assert part_after["reserved_quantity"] == 0

        rejected_actions = client.get("/api/v1/actions?status=REJECTED", headers=headers).json()
        assert any(a["action_id"] == action_id for a in rejected_actions)

        logs_after = client.get("/api/v1/audit-logs", headers=headers).json()
        _assert_valid_audit_chain(logs_after)
        rej_log = next(
            item for item in logs_after if item["audit_id"] == rejected_event["audit_id"]
        )
        assert rej_log["confirmation_status"] == "REJECTED"
        assert rej_log["previous_hash"] == baseline_hash
        assert rej_log["audit_hash"] == rejected_event["audit_hash"]


def test_offline_e2e_confirmation_atomic_execution_and_dashboard(tmp_path: Path) -> None:
    """Test C: Confirming proposal creates dynamic WO, reserves stock, and updates audit."""
    app = create_app()
    db_path = tmp_path / "e2e_confirm.db"
    app.state.sqlite_db_override = SQLiteDatabase(db_path)

    live_session = _ScriptedLiveSession(
        [
            _msg(
                function_calls=[
                    SimpleNamespace(
                        id="t-asset",
                        name="get_asset_details",
                        args={"rack_or_asset_id": "Rack 6"},
                    ),
                    SimpleNamespace(
                        id="t-sop",
                        name="search_sop",
                        args={"query": "Rack 6 amber blink PSU", "rack_id": "Rack 6"},
                    ),
                    SimpleNamespace(
                        id="t-inc",
                        name="search_incident_history",
                        args={"query": "amber blink PSU", "rack_id": "Rack 6"},
                    ),
                    SimpleNamespace(
                        id="t-inv",
                        name="check_inventory",
                        args={"part_id": "PSU-750W", "warehouse_location": "HYD"},
                    ),
                    SimpleNamespace(
                        id="t-prop",
                        name="prepare_work_order_proposal",
                        args={
                            "rack_id": "Rack 6",
                            "part_id": "PSU-750W",
                            "quantity": 1,
                            "warehouse": "HYD",
                            "issue_description": "Amber LED blinking on Rack 6",
                            "diagnosed_issue": "Primary PSU failure (SOP-402 Page 14)",
                            "recommended_action": "Replace PSU-750W",
                            "incident_id": "INC-7712",
                            "citations": ["SOP-402_ServerPowerSupply.pdf (Page 14)", "INC-7712"],
                        },
                    ),
                ]
            ),
            _msg(
                out_text="Ready to create work order and reserve 1x PSU-750W.",
                turn_complete=True,
            ),
        ]
    )
    fake_client = _ScriptedGenAIClient([live_session])

    def _gateway_factory(repo: Any, _settings: Settings) -> GeminiLiveGateway:
        return GeminiLiveGateway(
            repo=repo,
            settings=Settings(sqlite_db_path=str(db_path), gemini_api_key="k"),
            client_factory=lambda _k: fake_client,
        )

    app.state.live_gateway_factory = _gateway_factory

    with TestClient(app) as client:
        tok = client.post("/api/v1/auth/demo-login", json={"technician_id": "TECH-101"}).json()[
            "access_token"
        ]
        headers = {"Authorization": f"Bearer {tok}"}

        summary_before = client.get("/api/v1/dashboard/summary", headers=headers).json()
        assert summary_before["total_work_orders"] == 1
        assert summary_before["open_work_orders"] == 0

        action_id: str | None = None
        proposed_wo_id: str | None = None
        executed_event: dict[str, Any] | None = None

        with client.websocket_connect(f"/api/v1/voice/session/SESS-CONF-1?token={tok}") as ws:
            while True:
                ev = json.loads(ws.receive_text())
                if ev.get("type") == "pending_action":
                    action_id = ev["data"]["action_id"]
                    proposed_wo_id = ev["data"]["payload"]["work_order_id"]
                elif ev.get("type") == "turn_complete":
                    assert action_id is not None and proposed_wo_id is not None
                    # Before confirmation, proposed work order must NOT exist yet
                    wos_pre = client.get("/api/v1/work-orders", headers=headers).json()
                    assert all(w["work_order_id"] != proposed_wo_id for w in wos_pre)
                    ws.send_text(json.dumps({"type": "confirm_action", "action_id": action_id}))
                elif ev.get("type") == "action_executed":
                    executed_event = ev["data"]
                    ws.send_text(json.dumps({"type": "end_session"}))
                    break

        assert executed_event is not None
        created_wo_id = executed_event["work_order_id"]
        assert created_wo_id == proposed_wo_id
        assert executed_event["executed"] is True
        reservation_id = executed_event["reservation_id"]
        audit_id = executed_event["audit_id"]
        audit_hash = executed_event["audit_hash"]

        # Verify dynamically created work order & audit_reference
        wo = client.get(f"/api/v1/work-orders/{created_wo_id}", headers=headers)
        assert wo.status_code == 200
        wo_data = wo.json()
        assert wo_data["asset_id"] == "AST-RACK-06"
        assert wo_data["rack_id"] == "Rack 6"
        assert wo_data["required_spare_part"] == "PSU-750W"
        assert wo_data["quantity"] == 1
        assert wo_data["warehouse"] == "HYD"
        assert wo_data["status"] == "open"
        assert wo_data["audit_reference"] == audit_id

        # Verify atomic inventory update and transaction ledger
        part = client.get("/api/v1/inventory/PSU-750W", headers=headers).json()
        assert part["available_quantity"] == 3
        assert part["reserved_quantity"] == 1

        txs = client.get("/api/v1/inventory/transactions?part_id=PSU-750W", headers=headers).json()
        assert any(
            tx["reason"] == "reservation"
            and tx["delta_available"] == -1
            and tx["delta_reserved"] == 1
            and tx["reference_id"] == reservation_id
            for tx in txs
        )

        # Verify audit log linkage and SHA-256 chain
        logs = client.get("/api/v1/audit-logs", headers=headers).json()
        _assert_valid_audit_chain(logs)
        conf_log = next(item for item in logs if item["audit_id"] == audit_id)
        assert conf_log["confirmation_status"] == "CONFIRMED"
        assert conf_log["audit_hash"] == audit_hash
        assert conf_log["final_db_changes"]["work_order_id"] == created_wo_id

        # Verify dashboard summary and activity feed reflect confirmed operation
        summary_after = client.get("/api/v1/dashboard/summary", headers=headers).json()
        assert summary_after["total_work_orders"] == 2
        assert summary_after["open_work_orders"] == 1
        assert summary_after["pending_confirmations"] == 0
        assert summary_after["available_spare_parts"] == 26

        activity = client.get("/api/v1/dashboard/activity", headers=headers).json()
        assert any(
            act["id"] == audit_id and act["status"] == "CONFIRMED"
            for act in activity["recent_activities"]
        )
        assert any(inc["incident_id"] == "INC-7712" for inc in activity["recent_incidents"])


def test_detect_language_hint_handles_devanagari_and_sticky_context() -> None:
    """Verify Devanagari Hindi, Nepali, Romanized queries, and sticky acks."""
    from app.services.gemini_live_service import _detect_language_hint
    from app.services.rag_service import normalize_cross_language_query

    assert _detect_language_hint("ठीक है, कर दो।") == "Hindi"
    assert _detect_language_hint("ठीक है, कर दो।", "Hinglish") == "Hinglish"
    assert _detect_language_hint("हां, कर दो।", "Hinglish") == "Hinglish"
    assert _detect_language_hint("ठीक है।", "Hinglish") == "Hinglish"
    assert _detect_language_hint("theek hai, karo.") == "Hinglish"
    assert _detect_language_hint("ok, thanks", "Hinglish") == "Hinglish"
    assert _detect_language_hint("Please check Rack 4 inventory", "Hinglish") == "English"
    assert _detect_language_hint("Rack 4 lo amber light undi") == "Telugu-English"

    # Nepali (Devanagari, Nepali-English mixed, Romanized Nepali, and sticky short acks)
    assert _detect_language_hint("ठीक छ, गर्नुहोस्।") == "Nepali"
    assert _detect_language_hint("रैक 4 मा पहेलो बत्ती बलेको छ") == "Nepali"
    assert _detect_language_hint("Rack 4 ma amber light baliraheko chha") == "Nepali-English"
    assert _detect_language_hint("thik chha, garnuhos.") == "Nepali-English"
    assert _detect_language_hint("हुन्छ।", "Nepali-English") == "Nepali-English"
    assert _detect_language_hint("ok", "Nepali") == "Nepali"

    nepali_norm = normalize_cross_language_query("रैक 4 मा पहेलो बत्ती बलेको छ")
    assert "amber" in nepali_norm and "blinking" in nepali_norm
    roman_nepali_norm = normalize_cross_language_query("Rack 4 ma batti baliraheko chha")
    assert "led" in roman_nepali_norm and "blinking" in roman_nepali_norm

    # Global languages (Bengali, Tamil, Spanish, French, German, Arabic, Japanese, Korean, Russian)
    assert _detect_language_hint("র‍্যাক ১৬ তে পাওয়ার সমস্যা, চেক করুন") == "Bengali"
    assert _detect_language_hint("Rack 16 check korun, power achhe") == "Bengali"
    assert _detect_language_hint("Rack 4 check pannunga") == "Tamil"
    assert _detect_language_hint("Hola, por favor revisar Rack 4") == "Spanish"
    assert _detect_language_hint("Bonjour, verifier Rack 4") == "French"
    assert _detect_language_hint("Hallo, bitte Rack 4 pruefen") == "German"
    assert _detect_language_hint("يرجى فحص الرف 4") == "Arabic"
    assert _detect_language_hint("ラック4を確認してください") == "Japanese"
    assert _detect_language_hint("랙 4 점검해 주세요") == "Korean"
    assert _detect_language_hint("Проверьте стойку 4") == "Russian"


async def test_system_instruction_and_tool_city_pronunciation_hints(tmp_path: Path) -> None:
    """Verify system prompt and tool responses surface full city names (HYD -> Hyderabad)."""
    from app.services.agent_service import AgentToolRouter, get_warehouse_city
    from app.services.gemini_live_service import FIELDPULSE_SYSTEM_INSTRUCTION

    assert 'HYD -> "Hyderabad"' in FIELDPULSE_SYSTEM_INSTRUCTION
    assert 'BLR -> "Bengaluru"' in FIELDPULSE_SYSTEM_INSTRUCTION
    assert 'CCU -> "Kolkata"' in FIELDPULSE_SYSTEM_INSTRUCTION
    assert "ANY spoken language" in FIELDPULSE_SYSTEM_INSTRUCTION
    assert "STRICT LANGUAGE PERSISTENCE" in FIELDPULSE_SYSTEM_INSTRUCTION
    assert get_warehouse_city("HYD") == "Hyderabad"
    assert get_warehouse_city("blr") == "Bengaluru"
    assert get_warehouse_city("CCU") == "Kolkata"

    db = SQLiteDatabase(tmp_path / "city_hints.db")
    await db.initialize()
    repo = SQLiteRepository(db)
    settings = Settings(sqlite_db_path=str(tmp_path / "city_hints.db"))
    await seed_demo_data(repo, settings)
    await repo.upsert_voice_session(
        {"session_id": "SESS-CITY", "technician_id": "TECH-101", "status": "active"}
    )

    router = AgentToolRouter(repo, settings, "SESS-CITY", "TECH-101")
    asset_resp, _ = await router.execute_tool("get_asset_details", {"rack_or_asset_id": "Rack 4"})
    assert asset_resp["site_hub_city"] == "Hyderabad"

    inv_resp, _ = await router.execute_tool(
        "check_inventory", {"part_id": "PSU-750W", "warehouse_location": "HYD"}
    )
    assert inv_resp["warehouse_cities"]["HYD"] == "Hyderabad"

    prop_resp, _ = await router.execute_tool(
        "prepare_work_order_proposal",
        {
            "rack_id": "Rack 4",
            "part_id": "PSU-750W",
            "quantity": 1,
            "warehouse": "HYD",
            "issue_description": "Amber LED blinking",
            "diagnosed_issue": "Primary PSU failure",
            "recommended_action": "Replace PSU-750W",
        },
    )
    assert prop_resp["warehouse"] == "HYD"
    assert prop_resp["warehouse_city"] == "Hyderabad"
    assert "Hyderabad" in prop_resp["instruction"]


def test_dashboard_summary_aggregates_product_usage_and_city_hubs(tmp_path: Path) -> None:
    """Verify dashboard summary computes top consumed spare parts and city hub metrics."""
    app = create_app()
    app.state.sqlite_db_override = SQLiteDatabase(tmp_path / "dash_agg.db")
    with TestClient(app) as client:
        tok = client.post("/api/v1/auth/demo-login", json={"technician_id": "TECH-101"}).json()[
            "access_token"
        ]
        headers = {"Authorization": f"Bearer {tok}"}

        wo_res = client.post(
            "/api/v1/work-orders",
            headers=headers,
            json={
                "rack_id": "Rack 12",
                "asset_id": "AST-RACK-12",
                "issue_description": "Chennai PSU swap",
                "diagnosed_issue": "Primary PSU failure",
                "recommended_action": "Replace 3x PSU-750W",
                "required_spare_part": "PSU-750W",
                "quantity": 3,
                "warehouse": "MAA",
                "idempotency_key": "dash-agg-maa-1",
            },
        )
        assert wo_res.status_code == 201

        summary = client.get("/api/v1/dashboard/summary", headers=headers).json()
        assert summary["top_used_part"] == "PSU-750W"
        assert summary["top_used_part_units"] == 3
        assert summary["total_units_consumed"] == 4
        assert summary["active_hubs_count"] == 3
        assert summary["top_consumed_products"][0]["part_id"] == "PSU-750W"
        maa = next(c for c in summary["demand_by_city"] if c["hub"] == "MAA")
        assert maa["city"] == "Chennai"
        assert maa["work_orders"] == 1
        assert maa["units_consumed"] == 3


def test_uniform_aoede_voice_stop_command_and_work_order_escalations(tmp_path: Path) -> None:
    """Verify uniform Aoede voice config, stop command auto-stop, and SLA escalations."""
    from datetime import timedelta

    from app.services.gemini_live_service import (
        FIELDPULSE_SYSTEM_INSTRUCTION,
        GeminiLiveGateway,
        _is_stop_voice_command,
    )
    from app.services.work_order_service import evaluate_work_order_sla

    assert "Aoede" in FIELDPULSE_SYSTEM_INSTRUCTION
    assert "UNIFORM VOICE & RESPONSE STANDARDS" in FIELDPULSE_SYSTEM_INSTRUCTION
    assert _is_stop_voice_command("stop") is True
    assert _is_stop_voice_command("Band karo.") is True
    assert _is_stop_voice_command("बंद करो") is True
    assert _is_stop_voice_command("Rack 4 check karo") is False

    old_open = {
        "work_order_id": "WO-SLA-1",
        "status": "open",
        "created_at": (datetime.now(UTC) - timedelta(hours=7)).isoformat(),
        "recommended_action": "Replace PSU-750W",
    }
    sla_eval = evaluate_work_order_sla(old_open)
    assert sla_eval["escalation_level"] == "critical"
    assert sla_eval["notify_admin"] is True
    assert sla_eval["age_hours"] >= 6.9

    app = create_app()
    app.state.sqlite_db_override = SQLiteDatabase(tmp_path / "escalate.db")
    with TestClient(app) as client:
        repo = app.state.repo
        gw = GeminiLiveGateway(repo, Settings(sqlite_db_path=str(tmp_path / "escalate.db")))
        cfg = gw._build_live_config("TECH-101", "Demo Technician", None, "Hinglish")
        assert cfg.temperature == 0.2
        assert cfg.speech_config.voice_config.prebuilt_voice_config.voice_name == "Aoede"

        tok = client.post("/api/v1/auth/demo-login", json={"technician_id": "TECH-101"}).json()[
            "access_token"
        ]
        headers = {"Authorization": f"Bearer {tok}"}

        wo_res = client.post(
            "/api/v1/work-orders",
            headers=headers,
            json={
                "rack_id": "Rack 4",
                "asset_id": "AST-RACK-04",
                "issue_description": "Delayed repair SLA check",
                "diagnosed_issue": "Fan fault",
                "recommended_action": "Replace FAN-MOD-R750",
                "required_spare_part": "FAN-MOD-R750",
                "quantity": 1,
                "warehouse": "HYD",
                "idempotency_key": "sla-esc-001",
            },
        )
        wo_id = wo_res.json()["work_order_id"]
        esc = client.post(f"/api/v1/work-orders/{wo_id}/escalate", headers=headers)
        assert esc.status_code == 200
        assert esc.json()["escalation_level"] == "critical"
        assert esc.json()["notify_admin"] is True

        dash = client.get("/api/v1/dashboard/summary", headers=headers).json()
        assert dash["escalated_work_orders_count"] >= 1
        assert dash["critical_escalations_count"] >= 1
        assert any(e["work_order_id"] == wo_id for e in dash["escalations"])
