"""Bidirectional Gemini Live API WebSocket proxy using official google-genai SDK."""

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from google import genai
from google.genai import types

from app.core.config import Settings
from app.core.exceptions import AppException
from app.repositories.interfaces import FieldPulseRepository
from app.services.agent_service import AgentToolRouter, build_gemini_tool_declarations
from app.services.confirmation_service import ConfirmationService

logger = logging.getLogger(__name__)

FIELDPULSE_SYSTEM_INSTRUCTION = """You are FieldPulse AI, a real-time voice-to-voice Enterprise Knowledge and Decision Agent for data center and field service engineers in India.

CAPABILITIES & LANGUAGE:
- Understand natural English, Hindi, Telugu, Hinglish, and regional code-switched speech.
- Respond concisely and clearly in the technician's spoken language (e.g., Hinglish or English), suitable for noisy server rooms.

STRICT GROUNDING & SAFETY RULES:
1. NEVER fabricate SOP numbers, page numbers, ticket IDs, or stock quantities. Always invoke `get_asset_details`, `search_sop`, `search_incident_history`, and `check_inventory` first.
2. When citing documentation, explicitly mention the retrieved document name and page number (e.g., "SOP-402 Page 14") and any matching historical ticket (e.g., "INC-7712"). If no reliable match is found, state that clearly.
3. INTERRUPTIONS & CORRECTIONS: If the technician corrects an asset or Rack ID (e.g. "Sorry, Rack 4 nahi, Rack 6 hai"), immediately call `cancel_stale_proposals`, look up the corrected Rack ID with `get_asset_details`, re-check SOP/inventory, and proceed only with the corrected asset.
4. MANDATORY SPOKEN READ-BACK GATE: Never claim a Work Order is created or part is reserved until you call `prepare_work_order_proposal`, verbally read back ALL parameters (Rack ID, Part ID, Quantity, Warehouse Hub, and Work Order ID), wait for the technician's explicit verbal confirmation ("Haan, kar do" / "Yes proceed"), and then call `confirm_pending_action`.
5. If the technician says no or cancels, call `reject_pending_action` and confirm that no changes were made.
"""


def _detect_language_hint(text: str) -> str:
    lower = text.lower()
    hinglish_markers = {"hai", "karo", "raha", "nahi", "pe", "mein", "haan", "doon", "dekho"}
    telugu_markers = {"undi", "velugutundi", "marpu", "kavali", "chesi"}
    tokens = set(lower.split())
    if tokens & telugu_markers:
        return "Telugu-English"
    if tokens & hinglish_markers:
        return "Hinglish"
    return "English"


class GeminiLiveGateway:
    """Bridges browser WebSocket audio/events with Gemini Live API session."""

    def __init__(
        self,
        repo: FieldPulseRepository,
        settings: Settings,
        client_factory: Callable[[str], Any] | None = None,
    ) -> None:
        self.repo = repo
        self.settings = settings
        self.client_factory = client_factory or (lambda key: genai.Client(api_key=key))

    async def handle_session(
        self,
        websocket: WebSocket,
        session_id: str,
        technician_id: str,
        technician_name: str,
    ) -> None:
        """Run full-duplex WebSocket proxy for a single voice session."""
        await websocket.accept()
        now_iso = datetime.now(UTC).isoformat()

        await self.repo.upsert_voice_session(
            {
                "session_id": session_id,
                "technician_id": technician_id,
                "status": "active",
                "ui_state": "connecting",
                "detected_language": "Hinglish",
                "started_at": now_iso,
            }
        )
        await self._send_json(websocket, {"type": "ui_state", "state": "connecting"})

        if not self.settings.gemini_api_key:
            err_msg = (
                "GEMINI_API_KEY is not configured on the backend. "
                "Add GEMINI_API_KEY to backend/.env to enable real-time Gemini Live API audio."
            )
            await self._send_json(
                websocket,
                {
                    "type": "error",
                    "code": "GEMINI_API_KEY_MISSING",
                    "message": err_msg,
                },
            )
            await self._send_json(websocket, {"type": "ui_state", "state": "error"})
            await self.repo.upsert_voice_session(
                {
                    "session_id": session_id,
                    "technician_id": technician_id,
                    "status": "error",
                    "ui_state": "error",
                    "ended_at": datetime.now(UTC).isoformat(),
                }
            )
            await websocket.close(code=1008, reason="GEMINI_API_KEY missing")
            return

        router = AgentToolRouter(self.repo, self.settings, session_id, technician_id)
        confirmation = ConfirmationService(self.repo, self.settings)
        client = self.client_factory(self.settings.gemini_api_key)

        existing_session = await self.repo.get_voice_session(session_id)
        resumption_handle = existing_session.get("resumption_handle") if existing_session else None

        config = types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=self.settings.gemini_live_voice
                    )
                )
            ),
            system_instruction=types.Content(
                parts=[
                    types.Part(
                        text=(
                            f"{FIELDPULSE_SYSTEM_INSTRUCTION}\n"
                            f"Active technician: {technician_name} ({technician_id})."
                        )
                    )
                ]
            ),
            tools=build_gemini_tool_declarations(),
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            context_window_compression=types.ContextWindowCompressionConfig(
                sliding_window=types.SlidingWindow()
            ),
            session_resumption=types.SessionResumptionConfig(handle=resumption_handle)
            if resumption_handle
            else types.SessionResumptionConfig(),
        )

        last_user_audio_ts = time.perf_counter()

        try:
            async with client.aio.live.connect(
                model=self.settings.gemini_live_model, config=config
            ) as live_session:
                await self._send_json(
                    websocket,
                    {
                        "type": "session_ready",
                        "session_id": session_id,
                        "model": self.settings.gemini_live_model,
                    },
                )
                await self._send_json(websocket, {"type": "ui_state", "state": "listening"})

                stop_event = asyncio.Event()

                async def upstream_loop() -> None:
                    nonlocal last_user_audio_ts
                    try:
                        while not stop_event.is_set():
                            msg = await websocket.receive()
                            if msg.get("type") == "websocket.disconnect":
                                break
                            if "bytes" in msg and msg["bytes"] is not None:
                                last_user_audio_ts = time.perf_counter()
                                await live_session.send_realtime_input(
                                    audio=types.Blob(
                                        data=msg["bytes"],
                                        mime_type="audio/pcm;rate=16000",
                                    )
                                )
                            elif "text" in msg and msg["text"] is not None:
                                payload = json.loads(msg["text"])
                                ev_type = payload.get("type")
                                if ev_type == "text_input":
                                    last_user_audio_ts = time.perf_counter()
                                    text_val = str(payload.get("text", "")).strip()
                                    if text_val:
                                        lang = _detect_language_hint(text_val)
                                        await self._send_json(
                                            websocket, {"type": "language_detected", "language": lang}
                                        )
                                        await self.repo.append_conversation_message(
                                            {
                                                "session_id": session_id,
                                                "speaker": "technician",
                                                "text": text_val,
                                                "language": lang,
                                            }
                                        )
                                        await live_session.send_realtime_input(text=text_val)
                                elif ev_type == "audio_stream_end":
                                    await live_session.send_realtime_input(audio_stream_end=True)
                                elif ev_type == "client_barge_in":
                                    sup = await confirmation.supersede_session_actions(session_id)
                                    await self._send_json(
                                        websocket, {"type": "proposals_superseded", "count": sup}
                                    )
                                elif ev_type == "confirm_action":
                                    action_id = str(payload.get("action_id", ""))
                                    res = await confirmation.confirm_action(
                                        action_id=action_id,
                                        technician_id=technician_id,
                                        session_id=session_id,
                                        source="ui",
                                    )
                                    await self._send_json(
                                        websocket,
                                        {"type": "action_executed", "data": res.model_dump()},
                                    )
                                    await live_session.send_client_content(
                                        turns=types.Content(
                                            role="user",
                                            parts=[
                                                types.Part(
                                                    text=(
                                                        f"System note: Technician confirmed {action_id} "
                                                        f"in UI. {res.message} Announce completion briefly."
                                                    )
                                                )
                                            ],
                                        ),
                                        turn_complete=True,
                                    )
                                elif ev_type == "reject_action":
                                    action_id = str(payload.get("action_id", ""))
                                    rej = await confirmation.reject_action(
                                        action_id=action_id,
                                        technician_id=technician_id,
                                        source="ui",
                                    )
                                    await self._send_json(
                                        websocket,
                                        {"type": "action_rejected", "data": rej.model_dump()},
                                    )
                                elif ev_type == "end_session":
                                    break
                    finally:
                        stop_event.set()

                async def downstream_loop() -> None:
                    nonlocal last_user_audio_ts
                    first_audio_in_turn = True
                    while not stop_event.is_set():
                        received_any = False
                        async for response in live_session.receive():
                            received_any = True
                            if stop_event.is_set():
                                break
                            if getattr(response, "go_away", None):
                                await self._send_json(
                                    websocket,
                                    {
                                        "type": "go_away",
                                        "time_left": str(response.go_away.time_left),
                                    },
                                )

                            res_upd = getattr(response, "session_resumption_update", None)
                            if res_upd and getattr(res_upd, "new_handle", None):
                                await self.repo.upsert_voice_session(
                                    {
                                        "session_id": session_id,
                                        "technician_id": technician_id,
                                        "status": "active",
                                        "ui_state": "listening",
                                        "resumption_handle": res_upd.new_handle,
                                    }
                                )

                            content = getattr(response, "server_content", None)
                            if content:
                                if getattr(content, "interrupted", False) is True:
                                    first_audio_in_turn = True
                                    sup = await confirmation.supersede_session_actions(session_id)
                                    await self._send_json(
                                        websocket,
                                        {
                                            "type": "interrupted",
                                            "superseded_actions": sup,
                                        },
                                    )
                                    await self._send_json(
                                        websocket, {"type": "ui_state", "state": "listening"}
                                    )

                                if getattr(content, "interim_input_transcription", None):
                                    interim = content.interim_input_transcription.text
                                    if interim:
                                        await self._send_json(
                                            websocket,
                                            {"type": "interim_input_transcript", "text": interim},
                                        )

                                if getattr(content, "input_transcription", None):
                                    in_txt = content.input_transcription.text
                                    if in_txt:
                                        lang = _detect_language_hint(in_txt)
                                        await self._send_json(
                                            websocket,
                                            {
                                                "type": "input_transcript",
                                                "text": in_txt,
                                                "language": lang,
                                            },
                                        )
                                        await self.repo.append_conversation_message(
                                            {
                                                "session_id": session_id,
                                                "speaker": "technician",
                                                "text": in_txt,
                                                "language": lang,
                                            }
                                        )

                                if getattr(content, "model_turn", None) and content.model_turn.parts:
                                    for part in content.model_turn.parts:
                                        if (
                                            getattr(part, "inline_data", None)
                                            and part.inline_data.data
                                        ):
                                            if first_audio_in_turn:
                                                first_audio_in_turn = False
                                                ai_ms = round(
                                                    (time.perf_counter() - last_user_audio_ts)
                                                    * 1000.0,
                                                    1,
                                                )
                                                await self._send_json(
                                                    websocket,
                                                    {
                                                        "type": "latency_metrics",
                                                        "data": {"ai_latency_ms": ai_ms},
                                                    },
                                                )
                                                await self._send_json(
                                                    websocket,
                                                    {"type": "ui_state", "state": "speaking"},
                                                )
                                            await websocket.send_bytes(part.inline_data.data)

                                if getattr(content, "output_transcription", None):
                                    out_txt = content.output_transcription.text
                                    if out_txt:
                                        await self._send_json(
                                            websocket,
                                            {"type": "output_transcript", "text": out_txt},
                                        )
                                        await self.repo.append_conversation_message(
                                            {
                                                "session_id": session_id,
                                                "speaker": "ai",
                                                "text": out_txt,
                                                "language": "Hinglish",
                                            }
                                        )

                                if getattr(content, "turn_complete", False):
                                    first_audio_in_turn = True
                                    await self._send_json(websocket, {"type": "turn_complete"})
                                    await self._send_json(
                                        websocket, {"type": "ui_state", "state": "listening"}
                                    )

                            tool_call = getattr(response, "tool_call", None)
                            if tool_call and getattr(tool_call, "function_calls", None):
                                func_responses: list[types.FunctionResponse] = []
                                for call in tool_call.function_calls:
                                    try:
                                        res_data, ui_events = await router.execute_tool(
                                            call.name, dict(call.args or {})
                                        )
                                    except AppException as app_err:
                                        res_data = {
                                            "error": app_err.message,
                                            "error_code": app_err.error_code,
                                        }
                                        ui_events = []
                                    for ev in ui_events:
                                        await self._send_json(websocket, ev)
                                    func_responses.append(
                                        types.FunctionResponse(
                                            id=call.id,
                                            name=call.name,
                                            response=res_data,
                                        )
                                    )
                                await live_session.send_tool_response(
                                    function_responses=func_responses
                                )
                        if not received_any:
                            await asyncio.sleep(0.02)

                up_task = asyncio.create_task(upstream_loop())
                down_task = asyncio.create_task(downstream_loop())
                done, pending = await asyncio.wait(
                    [up_task, down_task], return_when=asyncio.FIRST_COMPLETED
                )
                for task in pending:
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await task
                for task in done:
                    exc = task.exception()
                    if exc and not isinstance(exc, WebSocketDisconnect):
                        raise exc

        except WebSocketDisconnect:
            logger.info("Voice WebSocket disconnected for session %s", session_id)
        except Exception as exc:
            logger.exception("Gemini Live gateway error in session %s", session_id)
            with contextlib.suppress(Exception):
                await self._send_json(
                    websocket,
                    {"type": "error", "code": "LIVE_GATEWAY_ERROR", "message": str(exc)},
                )
        finally:
            await self.repo.upsert_voice_session(
                {
                    "session_id": session_id,
                    "technician_id": technician_id,
                    "status": "closed",
                    "ui_state": "idle",
                    "ended_at": datetime.now(UTC).isoformat(),
                }
            )

    @staticmethod
    async def _send_json(websocket: WebSocket, payload: dict[str, Any]) -> None:
        await websocket.send_text(json.dumps(payload, default=str))
