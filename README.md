# FieldPulse AI – Voice-Powered Enterprise Knowledge & Decision Agent

FieldPulse AI is a real-time, voice-to-voice Enterprise Knowledge & Decision Agent built for field service engineers and data-center technicians working hands-busy in noisy industrial environments.

## Key Capabilities
- **Sub-Second Native Voice & Barge-In**: Bidirectional 16 kHz / 24 kHz PCM audio streaming via FastAPI WebSockets and the official `google-genai` Gemini Live API (`gemini-3.8-live`), with instant mid-sentence interruption handling.
- **Vernacular & Code-Switched Fluency**: Supports English, Hindi, Telugu, Hinglish, and regional code-switched speech while retrieving from English SOPs and historical RCA tickets.
- **Cross-Language Grounded RAG**: Page-cited SOP retrieval (e.g., `SOP-402, Page 14`) and past incident correlation (`INC-7712`), backed by local PDF indexing in Stage 1 and Vertex AI Search + GCS in Stage 2.
- **Mandatory Spoken Read-Back Safety Gate**: Separates autonomous read-only tool calls (`check_inventory`, `search_sop`, `search_incident_history`, `get_asset_details`) from server-gated write operations (`create_work_order`, `reserve_spare_part`, `update_work_order`) requiring explicit confirmation.
- **Live Telemetry & Immutable Audit Trail**: Sub-second latency breakdown and SHA-256 hash-chained audit records persisted to SQLite (Stage 1) or Cloud Firestore (Stage 2).

## Documentation
- [Architecture](docs/architecture.md)
- [Database Schema](docs/database_schema.md)
- [API Documentation](docs/api_documentation.md)
- [Setup Guide](docs/setup_guide.md)
