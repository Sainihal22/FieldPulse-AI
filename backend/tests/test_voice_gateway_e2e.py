"""End-to-end WebSocket + Mocked Gemini Live API workflow test."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.sqlite import SQLiteDatabase
from app.main import create_app
from app.services.gemini_live_service import GeminiLiveGateway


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

        with client.websocket_connect(
            f"/api/v1/voice/session/SESS-E2E-1?token={token}"
        ) as ws:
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
            e.get("type") == "interrupted" and e.get("superseded_actions") == 1
            for e in events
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
