"""Bidirectional Gemini Live API WebSocket proxy using official google-genai SDK."""

import asyncio
import contextlib
import json
import logging
import re
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect, status
from google import genai
from google.genai import types
from pydantic import ValidationError

from app.core.config import Settings
from app.core.exceptions import AppException
from app.repositories.interfaces import FieldPulseRepository
from app.services.agent_service import AgentToolRouter, build_gemini_tool_declarations
from app.services.confirmation_service import ConfirmationService

logger = logging.getLogger(__name__)

_SESSION_RESUMPTION_MAX_AGE_SECONDS = 7200

FIELDPULSE_SYSTEM_INSTRUCTION = """You are FieldPulse AI, a real-time voice-to-voice Enterprise Knowledge and Decision Agent for data center and field service engineers worldwide.

UNIFORM VOICE & RESPONSE STANDARDS (STRICT):
- Voice & Persona: Maintain one consistent, uniform, calm, professional, and helpful tone (`Aoede` voice) across every single turn. NEVER switch speaking style, gender persona, accent, or theatrical register mid-conversation.
- Speed & Clarity: Speak at a steady, conversational pace. Keep responses short, clear, and easy to understand in noisy server rooms (1 to 3 concise sentences max unless reading back required parameters).
- Global Language Support: Understand ANY spoken language or code-switched dialect worldwide (English, Hindi, Hinglish, Bengali, Marathi, Tamil, Telugu, Telugu-English, Kannada, Malayalam, Gujarati, Punjabi, Nepali, Nepali-English, Urdu, Spanish, French, German, Arabic, Japanese, Korean, Mandarin Chinese, etc.).
- Translation for Search Only: When calling `search_sop` and `search_incident_history`, translate fault symptoms into concise English technical search terms internally, then ALWAYS speak back to the technician strictly in their own spoken language.
- STRICT LANGUAGE PERSISTENCE (NEVER SWITCH SUDDENLY): Answer strictly in the exact language the user is speaking across EVERY turn — including short confirmations ("haan", "ठीक है", "हुन्छ", "ठीक छ", "hobe", "ok", "sí", "oui", "ja") and closing remarks.
  * NEVER switch suddenly to pure English (such as "Alright, let me know if you need any further assistance.") or another language when the user is speaking Hindi, Hinglish, Nepali, Telugu-English, Bengali, or any other non-English language.
  * Only speak pure English when the user themselves speaks English.

SPOKEN PRONUNCIATION & HUB NAMES:
- NEVER pronounce short city/warehouse codes literally as letters or acronyms in speech. Always speak the full city name naturally:
  * HYD -> "Hyderabad"
  * BLR -> "Bengaluru"
  * MAA -> "Chennai"
  * BOM / MUM -> "Mumbai"
  * DEL -> "Delhi"
  * PNQ -> "Pune"
  * CCU -> "Kolkata"
- For tool arguments (`check_inventory`, `prepare_work_order_proposal`), keep passing the exact uppercase hub code ("HYD", "BLR", "CCU", etc.).

STRICT GROUNDING & SAFETY RULES:
1. NEVER fabricate SOP numbers, page numbers, ticket IDs, or stock quantities. Always invoke `get_asset_details`, `search_sop`, `search_incident_history`, and `check_inventory` first.
2. TITLE-ONLY REFERENCES & ACTIONABLE STEPS (NO RAW CODES): Search across all enterprise document categories (SOPs, Technical Manuals, Incident Reports, Maintenance Checklists, Safety Guidelines, Inventory Catalogues, Warranty Agreements, Network Diagrams, and Troubleshooting FAQs). NEVER say raw document codes or IDs aloud (such as 'SOP-402', 'SOP-421', 'TECHM-401', 'HWM-101', or 'INC-7712'). Always cite ONLY the human-readable document title (for example: "According to the Server Power Supply Fault Diagnostics & Hot-Swap Replacement manual...") and immediately tell the user clearly step-by-step what action to take.
3. INTERRUPTIONS & CORRECTIONS: If the technician corrects an asset or Rack ID (e.g. "Sorry, Rack 4 nahi, Rack 6 hai"), immediately call `cancel_stale_proposals`, look up the corrected Rack ID with `get_asset_details`, re-check SOP/inventory, and proceed only with the corrected asset.
4. MANDATORY SPOKEN READ-BACK GATE: Never claim a Work Order is created or part is reserved until you call `prepare_work_order_proposal`, verbally read back ALL parameters (Rack ID, Part ID, Quantity, Warehouse City such as Hyderabad/Bengaluru/Kolkata, and Work Order ID), wait for the technician's explicit verbal confirmation in their active language, and then call `confirm_pending_action`.
5. VOICE INVENTORY ENTRY & HIERARCHICAL APPROVAL: If any user asks via voice to add a new spare part SKU or record incoming stock (e.g. "Add 5 units of PSU-750W in Hyderabad"), ALWAYS call `propose_inventory_entry`. Never execute stock changes unapproved — explain clearly that requests must be approved by an above-designation person (Inventory Manager, Operations Manager, or Admin).
6. If the technician says no or cancels, call `reject_pending_action` and confirm that no changes were made.
"""

_STOP_COMMAND_PHRASES = {
    "stop",
    "stop session",
    "stop listening",
    "stop interaction",
    "turn off",
    "end session",
    "band karo",
    "band kar do",
    "bas karo",
    "bas kar do",
    "ruko",
    "roko",
    "बंद करो",
    "बंद कर दो",
    "रोको",
    "रुको",
    "रोक्नुहोस्",
    "बन्द गर्नुहोस्",
    "बस गरौं",
    "thamo",
    "থামো",
    "বন্ধ করো",
}


def _is_stop_voice_command(text: str) -> bool:
    """Detect explicit stop/disconnect commands spoken or typed by the user."""
    cleaned = re.sub(r"[.!?,।]+$", "", text.strip().lower()).strip()
    return cleaned in _STOP_COMMAND_PHRASES

_NEPALI_DEVANAGARI_MARKERS = {
    "छ",
    "छन्",
    "छैन",
    "छु",
    "गर्नुहोस्",
    "गर्नुस्",
    "गर्नु",
    "गरौं",
    "गर्न",
    "हुन्छ",
    "हुँदैन",
    "होइन",
    "भयो",
    "भएको",
    "बलेको",
    "बलिरहेको",
    "तपाईं",
    "तपाइँ",
    "हामी",
    "मेरो",
    "राम्रो",
    "कृपया",
    "हेर्नुहोस्",
    "जाँच",
    "भन्नुहोस्",
    "दिनुहोस्",
    "चाहिन्छ",
    "मदत",
    "बिग्रिएको",
    "फेर्नुहोस्",
}
_HINDI_DEVANAGARI_MARKERS = {
    "है",
    "हैं",
    "हूँ",
    "करो",
    "करें",
    "कीजिए",
    "नहीं",
    "रहा",
    "रही",
    "रहे",
    "गया",
    "गई",
    "चाहिए",
    "आप",
    "बताइए",
    "देखिए",
    "हमारा",
}
_NEPALI_ROMAN_MARKERS = {
    "chha",
    "cha",
    "chhaina",
    "chaina",
    "garnuhos",
    "garnus",
    "garnu",
    "garau",
    "hunchha",
    "hunxa",
    "hoina",
    "bhayo",
    "bhaeko",
    "baleko",
    "baliraheko",
    "bigriyeko",
    "tapai",
    "tapain",
    "hamro",
    "ramro",
    "kripaya",
    "hernuhos",
    "janch",
    "chahiyo",
    "chahinchha",
    "bhannuhos",
    "phernuhos",
    "malai",
}
_HINGLISH_MARKERS = {
    "hai",
    "karo",
    "kar",
    "raha",
    "rahi",
    "rahe",
    "nahi",
    "nhi",
    "pe",
    "par",
    "mein",
    "haan",
    "han",
    "theek",
    "thik",
    "doon",
    "dekho",
    "kya",
    "gaya",
    "gayi",
    "batao",
    "chahiye",
    "accha",
    "acha",
    "ji",
    "aur",
}
_TELUGU_MARKERS = {
    "undi",
    "velugutundi",
    "marpu",
    "kavali",
    "chesi",
    "cheppu",
    "cheyyi",
    "sare",
    "ledu",
    "avunu",
    "inka",
}
_ROMAN_LANGUAGE_RULES: tuple[tuple[str, set[str]], ...] = (
    ("Telugu-English", _TELUGU_MARKERS),
    ("Nepali", _NEPALI_ROMAN_MARKERS),
    ("Hinglish", _HINGLISH_MARKERS),
    ("Bengali", {"kemon", "achhe", "ache", "korun", "lagbe", "bhalo", "hobe"}),
    ("Tamil", {"irukku", "pannunga", "parunga", "venum", "illa", "nandri"}),
    ("Spanish", {"hola", "gracias", "revisar", "buenos", "esta"}),
    ("French", {"bonjour", "merci", "verifier", "salut"}),
    ("German", {"hallo", "danke", "bitte", "pruefen", "guten"}),
    ("Portuguese", {"ola", "obrigado", "obrigada", "verificar"}),
)
_UNICODE_SCRIPT_RULES: tuple[tuple[str, str, str], ...] = (
    ("Bengali", "\u0980", "\u09ff"),
    ("Punjabi", "\u0a00", "\u0a7f"),
    ("Gujarati", "\u0a80", "\u0aff"),
    ("Odia", "\u0b00", "\u0b7f"),
    ("Tamil", "\u0b80", "\u0bff"),
    ("Telugu-English", "\u0c00", "\u0c7f"),
    ("Kannada", "\u0c80", "\u0cff"),
    ("Malayalam", "\u0d00", "\u0d7f"),
    ("Sinhala", "\u0d80", "\u0dff"),
    ("Thai", "\u0e00", "\u0e7f"),
    ("Arabic", "\u0600", "\u06ff"),
    ("Hebrew", "\u0590", "\u05ff"),
    ("Russian", "\u0400", "\u04ff"),
    ("Greek", "\u0370", "\u03ff"),
    ("Japanese", "\u3040", "\u30ff"),
    ("Korean", "\uac00", "\ud7af"),
    ("Chinese", "\u4e00", "\u9fff"),
)
_NEUTRAL_ACK_TOKENS = {
    "ok",
    "okay",
    "yes",
    "yeah",
    "yep",
    "no",
    "hmm",
    "hm",
    "done",
    "alright",
    "fine",
    "sure",
    "thanks",
    "thank",
    "you",
}


def _detect_language_hint(text: str, previous_language: str | None = None) -> str:
    """Infer technician language globally across Unicode scripts and Romanized dialects."""
    for lang_name, start_cp, end_cp in _UNICODE_SCRIPT_RULES:
        if any(start_cp <= ch <= end_cp for ch in text):
            return lang_name

    devanagari_tokens = set(re.findall(r"[\u0900-\u097f]+", text))
    has_latin_word = bool(re.search(r"[a-zA-Z]{2,}", text))
    if devanagari_tokens:
        is_nepali_text = bool(devanagari_tokens & _NEPALI_DEVANAGARI_MARKERS) or any(
            w.endswith(("मा", "होस्", "नुस्")) for w in devanagari_tokens
        )
        is_hindi_text = bool(devanagari_tokens & _HINDI_DEVANAGARI_MARKERS)
        if is_nepali_text or (
            previous_language in {"Nepali", "Nepali-English"} and not is_hindi_text
        ):
            if has_latin_word or previous_language == "Nepali-English":
                return "Nepali-English"
            return "Nepali"
        if has_latin_word or previous_language == "Hinglish":
            return "Hinglish"
        return "Hindi"

    tokens = set(re.findall(r"[a-z]+", text.lower()))
    for lang_name, markers in _ROMAN_LANGUAGE_RULES:
        if tokens & markers:
            if lang_name == "Nepali":
                return "Nepali-English" if has_latin_word else "Nepali"
            return lang_name
    if (not tokens or tokens <= _NEUTRAL_ACK_TOKENS) and previous_language:
        return previous_language
    if any("\u00c0" <= ch <= "\u024f" for ch in text):
        return (
            previous_language
            if previous_language and previous_language != "English"
            else "Multilingual"
        )
    return "English"


def _is_session_handle_stale(session_record: dict[str, Any]) -> bool:
    """Return True when an existing session's resumption state should not be reused."""
    if session_record.get("status") == "error":
        return True
    if not session_record.get("resumption_handle"):
        return False
    ref_ts = session_record.get("ended_at") or session_record.get("started_at")
    if not ref_ts:
        return False
    try:
        parsed = datetime.fromisoformat(str(ref_ts))
    except ValueError:
        return True
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return (datetime.now(UTC) - parsed).total_seconds() > _SESSION_RESUMPTION_MAX_AGE_SECONDS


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
        self.client_factory = client_factory or (
            lambda key: genai.Client(
                api_key=key,
                http_options=types.HttpOptions(
                    api_version="v1beta",
                    base_url="https://generativelanguage.googleapis.com",
                ),
            )
        )

    def _build_live_config(
        self,
        technician_id: str,
        technician_name: str,
        resumption_handle: str | None,
        preferred_language: str | None = None,
    ) -> types.LiveConnectConfig:
        """Construct Gemini Live session configuration with uniform Aoede voice."""
        lang_hint = (
            f"Locked technician language: {preferred_language}. Respond ONLY in this language."
            if preferred_language and preferred_language != "Auto-Detect"
            else "Always stay locked to the technician's active spoken language across turns."
        )
        return types.LiveConnectConfig(
            temperature=0.2,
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
                            f"Active technician: {technician_name} ({technician_id}).\n"
                            f"{lang_hint}"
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

    async def handle_session(
        self,
        websocket: WebSocket,
        session_id: str,
        technician_id: str,
        technician_name: str,
    ) -> None:
        """Run full-duplex WebSocket proxy for a single voice session."""
        # Retrieve existing session BEFORE accepting/upserting so resumption handles are preserved
        # and unauthorized cross-technician session attach attempts are rejected upfront.
        existing_session = await self.repo.get_voice_session(session_id)
        if existing_session and existing_session["technician_id"] != technician_id:
            await websocket.close(
                code=status.WS_1008_POLICY_VIOLATION,
                reason="Voice session belongs to another technician",
            )
            return

        await websocket.accept()
        now_iso = datetime.now(UTC).isoformat()
        confirmation = ConfirmationService(self.repo, self.settings)

        resumption_handle: str | None = None
        if existing_session:
            if _is_session_handle_stale(existing_session):
                await confirmation.supersede_session_actions(session_id)
                await self.repo.upsert_voice_session(
                    {
                        "session_id": session_id,
                        "technician_id": technician_id,
                        "status": "active",
                        "ui_state": "connecting",
                        "resumption_handle": None,
                        "ended_at": None,
                    }
                )
            else:
                resumption_handle = existing_session.get("resumption_handle")
                await self.repo.upsert_voice_session(
                    {
                        "session_id": session_id,
                        "technician_id": technician_id,
                        "status": "active",
                        "ui_state": "connecting",
                        "ended_at": None,
                    }
                )
        else:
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
                    "resumption_handle": None,
                    "ended_at": datetime.now(UTC).isoformat(),
                }
            )
            await websocket.close(code=1008, reason="GEMINI_API_KEY missing")
            return

        router = AgentToolRouter(self.repo, self.settings, session_id, technician_id)
        client = self.client_factory(self.settings.gemini_api_key)
        initial_language = str((existing_session or {}).get("detected_language") or "Hinglish")
        had_fatal_error = False
        session_ready_sent = False

        async def _connect_and_bridge(handle: str | None) -> None:
            nonlocal session_ready_sent
            session_ready_sent = False
            config = self._build_live_config(technician_id, technician_name, handle)
            last_user_audio_ts = time.perf_counter()
            active_language = initial_language
            locked_language: str | None = None
            input_buffer: list[str] = []
            output_buffer: list[str] = []
            cancelled_call_ids: set[str] = set()

            async def record_system_event(
                text: str, was_interrupted: bool = False
            ) -> None:
                if not text.strip():
                    return
                await self.repo.append_conversation_message(
                    {
                        "session_id": session_id,
                        "speaker": "system",
                        "text": text,
                        "language": active_language,
                        "was_interrupted": was_interrupted,
                        "is_read_back": False,
                    }
                )

            async def flush_input_buffer() -> None:
                nonlocal active_language
                if not input_buffer:
                    return
                full_text = "".join(input_buffer).strip()
                input_buffer.clear()
                if not full_text:
                    return
                lang = (
                    locked_language
                    if locked_language and locked_language != "Auto-Detect"
                    else _detect_language_hint(full_text, active_language)
                )
                active_language = lang
                await self.repo.upsert_voice_session(
                    {
                        "session_id": session_id,
                        "technician_id": technician_id,
                        "detected_language": lang,
                    }
                )
                await self._send_json(
                    websocket, {"type": "language_detected", "language": lang}
                )
                await self._send_json(
                    websocket,
                    {
                        "type": "input_transcript",
                        "text": full_text,
                        "language": lang,
                    },
                )
                await self.repo.append_conversation_message(
                    {
                        "session_id": session_id,
                        "speaker": "technician",
                        "text": full_text,
                        "language": lang,
                    }
                )
                if _is_stop_voice_command(full_text):
                    await record_system_event(
                        "Voice session turned off automatically on Stop command."
                    )
                    await self._send_json(
                        websocket,
                        {
                            "type": "auto_stop",
                            "reason": "stop_command",
                            "message": "Voice interaction turned off per Stop command.",
                        },
                    )
                    stop_event.set()

            async def flush_output_buffer(was_interrupted: bool = False) -> None:
                if not output_buffer:
                    return
                full_text = "".join(output_buffer).strip()
                output_buffer.clear()
                if not full_text:
                    return
                pending_now = await self.repo.list_pending_actions(
                    session_id=session_id, status="PENDING"
                )
                await self._send_json(
                    websocket,
                    {
                        "type": "output_transcript",
                        "text": full_text,
                        "was_interrupted": was_interrupted,
                    },
                )
                await self.repo.append_conversation_message(
                    {
                        "session_id": session_id,
                        "speaker": "ai",
                        "text": full_text,
                        "language": active_language,
                        "was_interrupted": was_interrupted,
                        "is_read_back": bool(pending_now),
                    }
                )

            async with client.aio.live.connect(
                model=self.settings.gemini_live_model, config=config
            ) as live_session:
                session_ready_sent = True
                await self._send_json(
                    websocket,
                    {
                        "type": "session_ready",
                        "session_id": session_id,
                        "model": self.settings.gemini_live_model,
                        "resumed": bool(handle),
                    },
                )
                await self._send_json(websocket, {"type": "ui_state", "state": "listening"})

                stop_event = asyncio.Event()

                async def upstream_loop() -> None:
                    nonlocal active_language, last_user_audio_ts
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
                                try:
                                    payload = json.loads(msg["text"])
                                except json.JSONDecodeError:
                                    await self._send_json(
                                        websocket,
                                        {
                                            "type": "error",
                                            "code": "INVALID_JSON",
                                            "message": "Malformed JSON control frame",
                                            "recoverable": True,
                                        },
                                    )
                                    continue

                                ev_type = payload.get("type")
                                if ev_type == "set_language":
                                    chosen = str(payload.get("language", "Auto-Detect")).strip()
                                    locked_language = (
                                        None if not chosen or chosen == "Auto-Detect" else chosen
                                    )
                                    if locked_language:
                                        active_language = locked_language
                                        await self._send_json(
                                            websocket,
                                            {
                                                "type": "language_detected",
                                                "language": locked_language,
                                            },
                                        )
                                        await live_session.send_client_content(
                                            turns=types.Content(
                                                role="user",
                                                parts=[
                                                    types.Part(
                                                        text=(
                                                            f"System instruction: Lock response "
                                                            f"language strictly to "
                                                            f"{locked_language} using the uniform "
                                                            f"Aoede voice."
                                                        )
                                                    )
                                                ],
                                            ),
                                            turn_complete=False,
                                        )
                                elif ev_type == "text_input":
                                    last_user_audio_ts = time.perf_counter()
                                    text_val = str(payload.get("text", "")).strip()
                                    if text_val:
                                        lang = (
                                            locked_language
                                            if locked_language and locked_language != "Auto-Detect"
                                            else _detect_language_hint(text_val, active_language)
                                        )
                                        active_language = lang
                                        await self.repo.upsert_voice_session(
                                            {
                                                "session_id": session_id,
                                                "technician_id": technician_id,
                                                "detected_language": lang,
                                            }
                                        )
                                        await self._send_json(
                                            websocket,
                                            {"type": "language_detected", "language": lang},
                                        )
                                        await self.repo.append_conversation_message(
                                            {
                                                "session_id": session_id,
                                                "speaker": "technician",
                                                "text": text_val,
                                                "language": lang,
                                            }
                                        )
                                        if _is_stop_voice_command(text_val):
                                            await record_system_event(
                                                "Voice session turned off on Stop command."
                                            )
                                            await self._send_json(
                                                websocket,
                                                {
                                                    "type": "auto_stop",
                                                    "reason": "stop_command",
                                                    "message": (
                                                        "Voice interaction turned off per Stop "
                                                        "command."
                                                    ),
                                                },
                                            )
                                            stop_event.set()
                                            break
                                        await live_session.send_realtime_input(text=text_val)
                                elif ev_type == "audio_stream_end":
                                    await live_session.send_realtime_input(audio_stream_end=True)
                                elif ev_type == "client_barge_in":
                                    sup = await confirmation.supersede_session_actions(session_id)
                                    await record_system_event(
                                        (
                                            f"Technician triggered barge-in and superseded {sup} "
                                            "pending proposal(s)."
                                            if sup > 0
                                            else "Technician triggered barge-in."
                                        ),
                                        was_interrupted=True,
                                    )
                                    await self._send_json(
                                        websocket, {"type": "proposals_superseded", "count": sup}
                                    )
                                elif ev_type == "confirm_action":
                                    action_id = str(payload.get("action_id", ""))
                                    try:
                                        res = await confirmation.confirm_action(
                                            action_id=action_id,
                                            technician_id=technician_id,
                                            session_id=session_id,
                                            source="ui",
                                        )
                                    except AppException as app_err:
                                        await self._send_json(
                                            websocket,
                                            {
                                                "type": "error",
                                                "code": app_err.error_code,
                                                "message": app_err.message,
                                                "recoverable": True,
                                            },
                                        )
                                        continue
                                    await record_system_event(res.message)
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
                                                        f"in UI. {res.message} Announce completion "
                                                        f"briefly in {active_language} using full "
                                                        "hub city names (e.g. Hyderabad instead of "
                                                        "HYD)."
                                                    )
                                                )
                                            ],
                                        ),
                                        turn_complete=True,
                                    )
                                elif ev_type == "reject_action":
                                    action_id = str(payload.get("action_id", ""))
                                    try:
                                        rej = await confirmation.reject_action(
                                            action_id=action_id,
                                            technician_id=technician_id,
                                            source="ui",
                                            session_id=session_id,
                                        )
                                    except AppException as app_err:
                                        await self._send_json(
                                            websocket,
                                            {
                                                "type": "error",
                                                "code": app_err.error_code,
                                                "message": app_err.message,
                                                "recoverable": True,
                                            },
                                        )
                                        continue
                                    await record_system_event(rej.message)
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
                            if res_upd:
                                is_resumable = getattr(res_upd, "resumable", None)
                                if is_resumable is False:
                                    await self.repo.upsert_voice_session(
                                        {
                                            "session_id": session_id,
                                            "technician_id": technician_id,
                                            "resumption_handle": None,
                                        }
                                    )
                                elif getattr(res_upd, "new_handle", None):
                                    await self.repo.upsert_voice_session(
                                        {
                                            "session_id": session_id,
                                            "technician_id": technician_id,
                                            "status": "active",
                                            "ui_state": "listening",
                                            "resumption_handle": res_upd.new_handle,
                                        }
                                    )

                            tool_cancel = getattr(response, "tool_call_cancellation", None)
                            if tool_cancel and getattr(tool_cancel, "ids", None):
                                cancelled_ids = [str(cid) for cid in tool_cancel.ids]
                                cancelled_call_ids.update(cancelled_ids)
                                await flush_input_buffer()
                                await flush_output_buffer(was_interrupted=True)
                                sup = await confirmation.supersede_session_actions(session_id)
                                await self._send_json(
                                    websocket,
                                    {
                                        "type": "tool_call_cancelled",
                                        "ids": cancelled_ids,
                                        "superseded_actions": sup,
                                    },
                                )
                                await self._send_json(
                                    websocket, {"type": "ui_state", "state": "listening"}
                                )

                            content = getattr(response, "server_content", None)
                            if content:
                                if getattr(content, "output_transcription", None):
                                    out_txt = content.output_transcription.text
                                    if out_txt:
                                        await flush_input_buffer()
                                        output_buffer.append(out_txt)

                                if getattr(content, "interrupted", False) is True:
                                    first_audio_in_turn = True
                                    await flush_input_buffer()
                                    await flush_output_buffer(was_interrupted=True)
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
                                        input_buffer.append(in_txt)

                                if getattr(content, "model_turn", None) and content.model_turn.parts:
                                    await flush_input_buffer()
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

                                if getattr(content, "turn_complete", False):
                                    first_audio_in_turn = True
                                    await flush_input_buffer()
                                    await flush_output_buffer(was_interrupted=False)
                                    await self._send_json(websocket, {"type": "turn_complete"})
                                    await self._send_json(
                                        websocket, {"type": "ui_state", "state": "listening"}
                                    )

                            tool_call = getattr(response, "tool_call", None)
                            if tool_call and getattr(tool_call, "function_calls", None):
                                await flush_input_buffer()
                                func_responses: list[types.FunctionResponse] = []
                                for call in tool_call.function_calls:
                                    call_id_str = str(call.id) if call.id is not None else ""
                                    if call_id_str and call_id_str in cancelled_call_ids:
                                        cancelled_call_ids.discard(call_id_str)
                                        continue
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
                                    except ValidationError as val_err:
                                        res_data = {
                                            "error": (
                                                f"Invalid arguments for '{call.name}': "
                                                f"{val_err.errors(include_url=False)}"
                                            ),
                                            "error_code": "VALIDATION_ERROR",
                                        }
                                        ui_events = []
                                    for ev in ui_events:
                                        if ev.get("type") in {"action_executed", "action_rejected"}:
                                            ev_msg = str(
                                                (ev.get("data") or {}).get("message", "")
                                            )
                                            await record_system_event(ev_msg)
                                        await self._send_json(websocket, ev)
                                    func_responses.append(
                                        types.FunctionResponse(
                                            id=call.id,
                                            name=call.name,
                                            response=res_data,
                                        )
                                    )
                                if func_responses:
                                    await live_session.send_tool_response(
                                        function_responses=func_responses
                                    )
                        if not received_any:
                            await asyncio.sleep(0.02)

                up_task = asyncio.create_task(upstream_loop())
                down_task = asyncio.create_task(downstream_loop())
                try:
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
                finally:
                    with contextlib.suppress(Exception):
                        await flush_input_buffer()
                    with contextlib.suppress(Exception):
                        await flush_output_buffer(was_interrupted=True)

        try:
            try:
                await _connect_and_bridge(resumption_handle)
            except WebSocketDisconnect:
                raise
            except Exception as exc:
                if not resumption_handle or session_ready_sent:
                    raise
                logger.warning(
                    "Session resumption failed for %s (%s); falling back to clean session",
                    session_id,
                    exc,
                )
                await self.repo.upsert_voice_session(
                    {
                        "session_id": session_id,
                        "technician_id": technician_id,
                        "resumption_handle": None,
                    }
                )
                superseded = await confirmation.supersede_session_actions(session_id)
                await self._send_json(
                    websocket,
                    {
                        "type": "session_resumption_fallback",
                        "superseded_actions": superseded,
                        "message": "Previous session could not be resumed; started a clean session.",
                    },
                )
                await _connect_and_bridge(None)

        except WebSocketDisconnect:
            logger.info("Voice WebSocket disconnected for session %s", session_id)
        except Exception as exc:
            had_fatal_error = True
            logger.exception("Gemini Live gateway error in session %s", session_id)
            with contextlib.suppress(Exception):
                await self._send_json(
                    websocket,
                    {"type": "error", "code": "LIVE_GATEWAY_ERROR", "message": str(exc)},
                )
        finally:
            ended_iso = datetime.now(UTC).isoformat()
            if had_fatal_error:
                with contextlib.suppress(Exception):
                    await confirmation.supersede_session_actions(session_id)
                await self.repo.upsert_voice_session(
                    {
                        "session_id": session_id,
                        "technician_id": technician_id,
                        "status": "error",
                        "ui_state": "error",
                        "resumption_handle": None,
                        "ended_at": ended_iso,
                    }
                )
            else:
                await self.repo.upsert_voice_session(
                    {
                        "session_id": session_id,
                        "technician_id": technician_id,
                        "status": "closed",
                        "ui_state": "idle",
                        "ended_at": ended_iso,
                    }
                )

    @staticmethod
    async def _send_json(websocket: WebSocket, payload: dict[str, Any]) -> None:
        await websocket.send_text(json.dumps(payload, default=str))
