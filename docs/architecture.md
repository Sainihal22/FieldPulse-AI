# FieldPulse AI – System Architecture

## 1. Overview
FieldPulse AI is a real-time, voice-to-voice Enterprise Knowledge & Decision Agent built for field service engineers and data-center technicians operating hands-busy in noisy industrial environments across India. Technicians speak naturally in English, Hindi, Telugu, Hinglish, or code-switched regional speech; FieldPulse AI bridges vernacular speech to English SOP manuals and historical RCA tickets in sub-second latency, checks live regional warehouse inventory, reads back proposed write actions for explicit verbal confirmation, and records an immutable SHA-256 hash-chained audit trail.

## 2. Four-Zone Cloud & Local Architecture
1. **Client Zone (React PWA + Web Audio API / AudioWorklet)**
   - Captures 16 kHz mono 16-bit PCM microphone audio with `echoCancellation`, `noiseSuppression`, and `autoGainControl` enabled for high-noise data-center environments.
   - Plays 24 kHz mono 16-bit PCM audio streamed from Gemini Live API with an interruptible AudioWorklet playback queue.
   - Displays a split-screen console matching the FieldPulse wireframe: Live Voice Session & Interruption Log (left) and Grounded Knowledge, Citations, Inventory & Action Execution Telemetry (right).

2. **Compute & Agent Orchestration Layer (FastAPI on Cloud Run)**
   - **WebSocket Gateway (`WS /api/v1/voice/session/{session_id}`)**: Authenticated proxy between the React browser client and Google Gemini Live API (`google-genai` SDK, `gemini-3.8-live`). Never exposes `GEMINI_API_KEY` to the browser.
   - **Four-Stage Agent**:
     - *Stage 1: Listen & Route* — Captures raw audio, detects interruptions/barge-in, and cancels stale generation & pending proposals immediately.
     - *Stage 2: Cross-Language Retrieve* — Translates vernacular/code-switched intent into English technical search queries over SOP PDFs and past RCA tickets with exact document/page citations.
     - *Stage 3: Auto-Read Tools* — Executes non-mutating tools (`search_sop`, `search_incident_history`, `check_inventory`, `get_asset_details`) autonomously and streams results to the UI.
     - *Stage 4: Gated Write Tools* — Uses `prepare_action_proposal` + `confirm_pending_action` + `reject_pending_action` so no database write occurs without backend-verified confirmation of a specific, non-expired `pending_action`.

3. **Enterprise Knowledge Layer**
   - **Stage 1 (Local Adapter)**: Local PDF storage + `pypdf` page-level extraction + cross-language Hinglish/Telugu/English term expansion and BM25/hybrid ranking.
   - **Stage 2 (Google Cloud)**: Google Cloud Storage (`GCS_SOP_BUCKET`) for PDFs and Vertex AI Search (`google-cloud-discoveryengine`) for semantic cross-language retrieval with page citations.

4. **Enterprise Action & Data Layer**
   - **Stage 1 (Local Adapter)**: Async SQLite (`aiosqlite`) with `BEGIN IMMEDIATE` transactional locking for concurrency-safe inventory reservations and work orders.
   - **Stage 2 (Google Cloud)**: Cloud Firestore (`google-cloud-firestore`) with `@firestore.async_transactional` atomic writes across all 11 collections.
