import {
  AlertCircle,
  CheckCircle2,
  Database,
  FileText,
  Mic,
  MicOff,
  PackageCheck,
  Send,
  ShieldAlert,
  Square,
  Volume2,
  XCircle,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { createAudioDuplexController } from "@/audio/pcmWorklets";
import { Badge, Button, Card } from "@/components/ui";
import { RecordedConversationsPanel } from "@/components/RecordedConversationsPanel";
import { WS_BASE_URL } from "@/services/apiClient";
import { fieldpulseApi } from "@/services/fieldpulseApi";
import { useAuthStore } from "@/store/authStore";
import type {
  ActionExecutionResult,
  AuditLog,
  InventoryCheckResult,
  KnowledgeSearchResponse,
  PendingAction,
  VoiceTranscriptEntry,
  VoiceUiState,
} from "@/types/api";

const UI_STATE_LABELS: Record<VoiceUiState, { label: string; tone: "slate" | "blue" | "emerald" | "amber" | "rose" | "indigo" }> = {
  idle: { label: "Idle", tone: "slate" },
  connecting: { label: "Connecting...", tone: "blue" },
  listening: { label: "Listening (16kHz/24kHz PCM)", tone: "emerald" },
  processing: { label: "Processing", tone: "blue" },
  retrieving_knowledge: { label: "Retrieving Knowledge", tone: "indigo" },
  checking_inventory: { label: "Checking Inventory", tone: "blue" },
  speaking: { label: "Speaking", tone: "emerald" },
  awaiting_confirmation: { label: "Awaiting Confirmation", tone: "amber" },
  executing_action: { label: "Executing Action", tone: "indigo" },
  completed: { label: "Completed", tone: "emerald" },
  error: { label: "Error", tone: "rose" },
};

export function LiveVoicePage() {
  const token = useAuthStore((s) => s.token);
  const technician = useAuthStore((s) => s.technician);
  const [searchParams] = useSearchParams();

  const [sessionId, setSessionId] = useState(() => `SESS-${Date.now().toString(36).toUpperCase()}`);
  const [uiState, setUiState] = useState<VoiceUiState>("idle");
  const [connected, setConnected] = useState(false);
  const [micActive, setMicActive] = useState(false);
  const [noiseSuppression, setNoiseSuppression] = useState(true);
  const [language, setLanguage] = useState("Hinglish");
  const [rmsLevel, setRmsLevel] = useState(0);
  const [interimText, setInterimText] = useState("");
  const [textInput, setTextInput] = useState(() => searchParams.get("prompt") ?? "");
  const [languageLock, setLanguageLock] = useState("Auto-Detect");
  const [idleSecondsLeft, setIdleSecondsLeft] = useState(8);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const [transcripts, setTranscripts] = useState<VoiceTranscriptEntry[]>([]);
  const [ragResults, setRagResults] = useState<KnowledgeSearchResponse | null>(null);
  const [inventoryResult, setInventoryResult] = useState<InventoryCheckResult | null>(null);
  const [pendingAction, setPendingAction] = useState<PendingAction | null>(null);
  const [executedResult, setExecutedResult] = useState<ActionExecutionResult | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditLog[]>([]);
  const [latencies, setLatencies] = useState({
    ai_latency_ms: 0,
    rag_latency_ms: 0,
    inventory_latency_ms: 0,
    work_order_latency_ms: 0,
  });

  const wsRef = useRef<WebSocket | null>(null);
  const audioRef = useRef(createAudioDuplexController());
  const languageRef = useRef(language);
  languageRef.current = language;
  const lastActivityRef = useRef<number>(Date.now());

  const markVoiceActivity = () => {
    lastActivityRef.current = Date.now();
    setIdleSecondsLeft(8);
  };

  const setActiveLanguage = (nextLang: string) => {
    languageRef.current = nextLang;
    setLanguage(nextLang);
  };

  const closeSocketSafely = (ws: WebSocket | null, sendEndSignals = true) => {
    if (!ws) return;
    ws.onopen = null;
    ws.onmessage = null;
    ws.onerror = null;
    ws.onclose = null;
    if (sendEndSignals && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "audio_stream_end" }));
      ws.send(JSON.stringify({ type: "end_session" }));
    }
    if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
      ws.close();
    }
    if (wsRef.current === ws) {
      wsRef.current = null;
    }
  };

  const waveformBars = useMemo(() => {
    const level = micActive ? Math.min(1, rmsLevel * 7) : 0.05;
    return Array.from({ length: 24 }, (_, idx) => {
      const wave = Math.abs(Math.sin(idx * 0.65 + level * 8));
      return Math.max(12, Math.round((0.2 + level * 0.8 * wave) * 100));
    });
  }, [micActive, rmsLevel]);

  useEffect(() => {
    const audio = audioRef.current;
    return () => {
      closeSocketSafely(wsRef.current, true);
      void audio.close();
    };
  }, []);

  const appendTranscript = (entry: Omit<VoiceTranscriptEntry, "id" | "timestamp">) => {
    setTranscripts((prev) => [
      ...prev,
      {
        ...entry,
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        timestamp: new Date().toISOString(),
      },
    ]);
  };

  const handleServerEvent = (ev: Record<string, unknown>) => {
    const type = String(ev.type || "");
    const currentLang = languageRef.current;

    if (type === "ui_state") {
      setUiState(ev.state as VoiceUiState);
      if (ev.state !== "listening") {
        markVoiceActivity();
      }
    } else if (type === "session_ready") {
      setConnected(true);
      markVoiceActivity();
      setErrorBanner(null);
    } else if (type === "auto_stop") {
      const stopMsg = String(ev.message || "Voice session stopped automatically.");
      audioRef.current.flushPlayback();
      appendTranscript({
        speaker: "system",
        text: stopMsg,
        language: currentLang,
      });
      void stopVoiceSession(stopMsg);
    } else if (type === "language_detected") {
      setActiveLanguage(String(ev.language || "Hinglish"));
    } else if (type === "interim_input_transcript") {
      markVoiceActivity();
      setInterimText(String(ev.text || ""));
    } else if (type === "input_transcript") {
      markVoiceActivity();
      setInterimText("");
      const detectedLang = ev.language ? String(ev.language) : currentLang;
      if (ev.language) setActiveLanguage(detectedLang);
      appendTranscript({
        speaker: "technician",
        text: String(ev.text || ""),
        language: detectedLang,
      });
    } else if (type === "output_transcript") {
      markVoiceActivity();
      appendTranscript({
        speaker: "ai",
        text: String(ev.text || ""),
        language: currentLang,
        wasInterrupted: Boolean(ev.was_interrupted),
      });
    } else if (type === "interrupted") {
      audioRef.current.flushPlayback();
      setPendingAction(null);
      appendTranscript({
        speaker: "system",
        text: "Barge-in detected: stopped previous playback and cancelled stale proposals.",
        language: currentLang,
        wasInterrupted: true,
      });
    } else if (type === "proposals_superseded") {
      setPendingAction(null);
      const count = Number(ev.count || 0);
      if (count > 0) {
        appendTranscript({
          speaker: "system",
          text: `Superseded ${count} stale pending proposal(s).`,
          language: currentLang,
          wasInterrupted: true,
        });
      }
    } else if (type === "tool_call_cancelled") {
      audioRef.current.flushPlayback();
      setPendingAction(null);
      const ids = Array.isArray(ev.ids) ? ev.ids.map(String).join(", ") : "";
      appendTranscript({
        speaker: "system",
        text: ids
          ? `Cancelled pending tool call(s) (${ids}) due to interruption.`
          : "Cancelled pending tool call(s) due to interruption.",
        language: currentLang,
        wasInterrupted: true,
      });
    } else if (type === "session_resumption_fallback") {
      setPendingAction(null);
      const msg = String(
        ev.message || "Previous session could not be resumed; started a clean session.",
      );
      setErrorBanner(msg);
      appendTranscript({
        speaker: "system",
        text: msg,
        language: currentLang,
      });
    } else if (type === "go_away") {
      const timeLeft = ev.time_left ? ` (${String(ev.time_left)})` : "";
      const msg = `Gemini Live session expiring soon${timeLeft}. Stop and start a new session to continue.`;
      setErrorBanner(msg);
      appendTranscript({
        speaker: "system",
        text: msg,
        language: currentLang,
      });
    } else if (type === "rag_results") {
      setRagResults(ev.data as KnowledgeSearchResponse);
    } else if (type === "inventory_result") {
      setInventoryResult(ev.data as InventoryCheckResult);
    } else if (type === "pending_action") {
      setPendingAction(ev.data as PendingAction);
      setExecutedResult(null);
    } else if (type === "action_executed") {
      const result = ev.data as ActionExecutionResult;
      setErrorBanner(null);
      setExecutedResult(result);
      setPendingAction(result.action);
      appendTranscript({
        speaker: "system",
        text: result.message,
        language: currentLang,
      });
    } else if (type === "action_rejected") {
      const result = ev.data as ActionExecutionResult;
      setErrorBanner(null);
      setExecutedResult(result);
      setPendingAction(null);
      appendTranscript({
        speaker: "system",
        text: result.message,
        language: currentLang,
      });
    } else if (type === "audit_event") {
      setAuditEvents((prev) => [ev.data as AuditLog, ...prev.slice(0, 9)]);
    } else if (type === "latency_metrics") {
      const data = ev.data as Record<string, number>;
      setLatencies((prev) => ({ ...prev, ...data }));
    } else if (type === "error") {
      const msg = String(ev.message || "Voice gateway error");
      setErrorBanner(msg);
      if (ev.recoverable === true) {
        appendTranscript({
          speaker: "system",
          text: msg,
          language: currentLang,
        });
      } else {
        setUiState("error");
      }
    }
  };

  const startVoiceSession = async () => {
    if (!token) return;
    closeSocketSafely(wsRef.current, true);
    await audioRef.current.stopCapture();
    closeSocketSafely(wsRef.current, true);
    setMicActive(false);
    setConnected(false);
    setErrorBanner(null);

    const newId = `SESS-${Date.now().toString(36).toUpperCase()}`;
    setSessionId(newId);
    setUiState("connecting");

    const wsUrl = `${WS_BASE_URL}/voice/session/${encodeURIComponent(newId)}?token=${encodeURIComponent(token)}`;
    const ws = new WebSocket(wsUrl);
    ws.binaryType = "arraybuffer";
    wsRef.current = ws;

    ws.onopen = async () => {
      if (wsRef.current !== ws) return;
      try {
        await audioRef.current.startCapture(
          (pcm16k) => {
            if (wsRef.current === ws && ws.readyState === WebSocket.OPEN) {
              ws.send(pcm16k);
            }
          },
          (rms) => {
            if (wsRef.current === ws) {
              setRmsLevel(rms);
              if (rms > 0.03) {
                markVoiceActivity();
              }
            }
          },
          noiseSuppression,
        );
        if (wsRef.current === ws) {
          setMicActive(true);
        }
      } catch (err) {
        if (wsRef.current === ws) {
          setErrorBanner(
            err instanceof Error
              ? `Microphone access failed: ${err.message}. You can still send text turns on an active Gemini Live session.`
              : "Microphone unavailable",
          );
        }
      }
    };

    ws.onmessage = async (event) => {
      if (wsRef.current !== ws) return;
      if (event.data instanceof ArrayBuffer) {
        markVoiceActivity();
        await audioRef.current.enqueuePlayback24k(event.data);
        return;
      }
      if (typeof event.data === "string") {
        try {
          handleServerEvent(JSON.parse(event.data) as Record<string, unknown>);
        } catch {
          setErrorBanner("Received malformed server event payload.");
        }
      }
    };

    ws.onerror = () => {
      if (wsRef.current !== ws) return;
      setErrorBanner("WebSocket connection error. Verify backend is running on port 8000.");
      setUiState("error");
    };

    ws.onclose = () => {
      if (wsRef.current !== ws) return;
      wsRef.current = null;
      setConnected(false);
      setMicActive(false);
      void audioRef.current.stopCapture();
      setUiState((prev) => (prev === "error" ? "error" : "idle"));
    };
  };

  const stopVoiceSession = async (reasonNote?: string) => {
    closeSocketSafely(wsRef.current, true);
    await audioRef.current.stopCapture();
    closeSocketSafely(wsRef.current, true);
    setMicActive(false);
    setConnected(false);
    setUiState("idle");
    if (reasonNote) {
      setErrorBanner(reasonNote);
    }
  };

  useEffect(() => {
    if (!connected || uiState !== "listening") {
      return undefined;
    }
    const timer = window.setInterval(() => {
      const elapsedSec = Math.floor((Date.now() - lastActivityRef.current) / 1000);
      const remaining = Math.max(0, 8 - elapsedSec);
      setIdleSecondsLeft(remaining);
      if (elapsedSec >= 8) {
        window.clearInterval(timer);
        const msg = "Voice interaction automatically turned off after 8 seconds of inactivity.";
        appendTranscript({
          speaker: "system",
          text: msg,
          language: languageRef.current,
        });
        void stopVoiceSession(msg);
      }
    }, 500);
    return () => window.clearInterval(timer);
  }, [connected, uiState]);

  const triggerBargeIn = () => {
    audioRef.current.flushPlayback();
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "client_barge_in" }));
    }
    setPendingAction(null);
    appendTranscript({
      speaker: "system",
      text: "Technician triggered barge-in — audio queue flushed and stale proposals cancelled.",
      language: languageRef.current,
      wasInterrupted: true,
    });
  };

  const sendTextTurn = (e: React.FormEvent) => {
    e.preventDefault();
    if (!textInput.trim() || wsRef.current?.readyState !== WebSocket.OPEN) return;
    markVoiceActivity();
    wsRef.current.send(JSON.stringify({ type: "text_input", text: textInput.trim() }));
    setTextInput("");
  };

  const handleConfirm = async () => {
    if (!pendingAction) return;
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({ type: "confirm_action", action_id: pendingAction.action_id }),
      );
      return;
    }
    try {
      const res = await fieldpulseApi.confirmAction(pendingAction.action_id, sessionId);
      setErrorBanner(null);
      setExecutedResult(res);
      setPendingAction(res.action);
    } catch (err) {
      setErrorBanner(
        err instanceof Error ? err.message : "Failed to confirm pending action.",
      );
    }
  };

  const handleReject = async () => {
    if (!pendingAction) return;
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({ type: "reject_action", action_id: pendingAction.action_id }),
      );
      return;
    }
    try {
      const res = await fieldpulseApi.rejectAction(pendingAction.action_id);
      setErrorBanner(null);
      setExecutedResult(res);
      setPendingAction(null);
    } catch (err) {
      setErrorBanner(
        err instanceof Error ? err.message : "Failed to reject pending action.",
      );
    }
  };

  const stateMeta = UI_STATE_LABELS[uiState];

  return (
    <div className="space-y-4">
      {/* Slide 6 Top Console Header */}
      <div className="rounded-xl bg-gradient-to-r from-[#060d1f] via-[#0b1630] to-[#132247] text-white px-5 py-3.5 flex flex-wrap items-center justify-between gap-4 shadow-md">
        <div className="flex items-center gap-3">
          <div className="h-3 w-3 rounded-full bg-emerald-400 animate-pulse" />
          <div>
            <p className="text-sm font-bold">
              Live Voice-to-Voice Field Console
            </p>
            <p className="text-[11px] text-slate-300">
              Session {sessionId} · Technician {technician?.technician_id} ({technician?.assigned_hub})
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          <Badge tone={connected ? "emerald" : "slate"}>
            {connected ? "● LIVE AUDIO" : "OFFLINE"}
          </Badge>
          <Badge tone={stateMeta.tone}>{stateMeta.label}</Badge>
          <Badge tone="indigo">Voice: Aoede (Uniform)</Badge>
          {connected && uiState === "listening" && (
            <Badge tone={idleSecondsLeft <= 3 ? "amber" : "slate"}>
              Auto-off: {idleSecondsLeft}s idle
            </Badge>
          )}
          <select
            aria-label="Lock conversation language"
            value={languageLock}
            onChange={(e) => {
              const nextLang = e.target.value;
              setLanguageLock(nextLang);
              if (nextLang !== "Auto-Detect") {
                setActiveLanguage(nextLang);
              }
              if (wsRef.current?.readyState === WebSocket.OPEN) {
                wsRef.current.send(JSON.stringify({ type: "set_language", language: nextLang }));
              }
            }}
            className="rounded-full bg-white/10 border border-white/20 px-2.5 py-1 text-xs text-white"
          >
            {[
              "Auto-Detect",
              "English",
              "Hinglish",
              "Hindi",
              "Nepali",
              "Bengali",
              "Telugu-English",
              "Tamil",
              "Spanish",
              "French",
              "German",
              "Arabic",
              "Japanese",
            ].map((langOpt) => (
              <option key={langOpt} value={langOpt} className="text-slate-900">
                Lang: {langOpt}
              </option>
            ))}
          </select>
          <span className="rounded-full bg-white/10 px-3 py-1 font-mono">
            AI Latency: {Math.round(latencies.ai_latency_ms)} ms | {language}
          </span>
        </div>
      </div>

      {errorBanner && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 flex items-start gap-2.5 text-xs text-rose-800">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-rose-600" />
          <div>
            <p className="font-semibold">Live Voice Connection Notice</p>
            <p className="mt-0.5">{errorBanner}</p>
          </div>
        </div>
      )}

      {/* Slide 6 Split-Screen Layout */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5 items-start">
        {/* LEFT PANEL: Live Voice Session & Interruption Log */}
        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-bold text-slate-900">
                Live Voice Session &amp; Interruption Log
              </h3>
            </div>
            <div className="flex items-center gap-2">
              {!connected ? (
                <Button onClick={startVoiceSession}>
                  <Mic className="h-4 w-4" />
                  Start Voice Session
                </Button>
              ) : (
                <>
                  <Button variant="secondary" onClick={triggerBargeIn}>
                    <Volume2 className="h-4 w-4 text-amber-600" />
                    Barge-In
                  </Button>
                  <Button variant="danger" onClick={() => stopVoiceSession()}>
                    <Square className="h-3.5 w-3.5" />
                    Stop
                  </Button>
                </>
              )}
            </div>
          </div>

          {/* Animated Microphone & Live Audio Waveform */}
          <div className="rounded-xl border border-blue-200 bg-blue-50/70 p-4 flex items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <div
                className={`h-11 w-11 rounded-full flex items-center justify-center transition-all ${
                  micActive
                    ? "bg-blue-600 text-white ring-4 ring-blue-300/60"
                    : "bg-slate-200 text-slate-600"
                }`}
              >
                {micActive ? <Mic className="h-5 w-5" /> : <MicOff className="h-5 w-5" />}
              </div>
              <div>
                <p className="text-xs font-bold text-blue-950">
                  {stateMeta.label}
                </p>
                <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-600 mt-0.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={noiseSuppression}
                    onChange={(e) => setNoiseSuppression(e.target.checked)}
                    disabled={micActive}
                  />
                  Acoustic Noise Suppression (Server Room)
                </label>
              </div>
            </div>
            <div className="flex items-end gap-1 h-10">
              {waveformBars.map((height, idx) => (
                <span
                  key={idx}
                  style={{ height: `${height}%` }}
                  className={`w-1.5 rounded-full transition-all duration-100 ${
                    micActive ? "bg-blue-600" : "bg-slate-300"
                  }`}
                />
              ))}
            </div>
          </div>

          {/* Conversation Transcript */}
          <div className="space-y-2.5 max-h-[360px] overflow-y-auto pr-1">
            {transcripts.length === 0 && !interimText && (
              <div className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-xs text-slate-500">
                Start a voice session and say e.g.{" "}
                <span className="font-semibold text-slate-700">
                  &ldquo;Rack 4 pe amber blink ho raha hai, SOP check karo&rdquo;
                </span>
              </div>
            )}

            {transcripts.map((msg) => (
              <div
                key={msg.id}
                className={`rounded-lg border p-3 text-xs ${
                  msg.wasInterrupted
                    ? "border-rose-200 bg-rose-50 text-rose-900"
                    : msg.speaker === "ai"
                      ? "border-emerald-200 bg-emerald-50/70 text-emerald-950"
                      : msg.speaker === "system"
                        ? "border-slate-200 bg-slate-50 text-slate-700"
                        : "border-blue-200 bg-blue-50/60 text-slate-900"
                }`}
              >
                <div className="flex items-center justify-between mb-1">
                  <span className="font-bold uppercase tracking-wide text-[10px]">
                    {msg.speaker === "technician"
                      ? `Technician (${msg.language})`
                      : msg.speaker === "ai"
                        ? "FieldPulse AI"
                        : msg.wasInterrupted
                          ? "Interrupted Mid-Sentence"
                          : "System Event"}
                  </span>
                  <span className="text-[10px] opacity-70 font-mono">
                    {new Date(msg.timestamp).toLocaleTimeString()}
                  </span>
                </div>
                <p className="leading-relaxed">{msg.text}</p>
              </div>
            ))}

            {interimText && (
              <div className="rounded-lg border border-dashed border-blue-300 bg-blue-50/40 p-2.5 text-xs text-blue-800 italic">
                Hearing: {interimText}
              </div>
            )}
          </div>

          {/* Optional Direct Text Turn on Live Session */}
          <form onSubmit={sendTextTurn} className="flex gap-2 pt-2 border-t border-slate-100">
            <input
              value={textInput}
              onChange={(e) => setTextInput(e.target.value)}
              placeholder={
                connected
                  ? "Send text turn into active Gemini Live session..."
                  : "Start voice session first to stream audio or text..."
              }
              disabled={!connected}
              className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none disabled:bg-slate-50"
            />
            <Button type="submit" size="sm" disabled={!connected || !textInput.trim()}>
              <Send className="h-3.5 w-3.5" />
              Send
            </Button>
          </form>

          {/* Pending Safety Gate Confirmation Card */}
          {pendingAction && pendingAction.status === "PENDING" && (() => {
            const isHierarchicalEntry = pendingAction.action_type === "inventory_entry";
            const requiredApprovers = Array.isArray(pendingAction.payload?.required_approver_roles)
              ? (pendingAction.payload.required_approver_roles as string[])
              : ["inventory_manager", "operations_manager", "admin"];
            const canApproveEntry =
              !isHierarchicalEntry ||
              (technician?.role ? requiredApprovers.includes(technician.role) : false);
            return (
              <div className="rounded-xl border-2 border-amber-400 bg-amber-50 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 text-xs font-bold text-amber-900">
                    <ShieldAlert className="h-4 w-4 text-amber-600" />
                    Mandatory Read-Back Confirmation Gate ({pendingAction.action_id})
                  </span>
                  <Badge tone="amber">
                    {isHierarchicalEntry ? "ABOVE-DESIGNATION APPROVAL" : "AWAITING CONFIRMATION"}
                  </Badge>
                </div>
                <p className="text-xs text-amber-950 leading-relaxed">
                  {pendingAction.read_back_summary}
                </p>
                {!canApproveEntry && (
                  <p className="text-[11px] font-medium text-amber-900 bg-amber-100/80 border border-amber-300 rounded px-2.5 py-1.5">
                    Pending above-designation sign-off in Inventory Console (requires:{" "}
                    {requiredApprovers.join(" / ")}).
                  </p>
                )}
                <div className="flex items-center gap-2">
                  <Button
                    variant="success"
                    size="sm"
                    disabled={!canApproveEntry}
                    onClick={handleConfirm}
                  >
                    <CheckCircle2 className="h-4 w-4" />
                    Confirm &amp; Execute Write
                  </Button>
                  <Button variant="danger" size="sm" onClick={handleReject}>
                    <XCircle className="h-4 w-4" />
                    Reject Proposal
                  </Button>
                </div>
              </div>
            );
          })()}
        </Card>

        {/* RIGHT PANEL: Grounded Knowledge & Backend Actions */}
        <div className="space-y-4">
          {/* Card 1: Retrieved Enterprise Sources & Citations */}
          <Card className="p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-bold uppercase tracking-wider text-amber-800 flex items-center gap-2">
                <FileText className="h-4 w-4" />
                Retrieved English Enterprise Sources
              </h3>
              <span className="text-[11px] font-mono text-slate-500">
                RAG: {Math.round(latencies.rag_latency_ms)} ms
              </span>
            </div>

            {!ragResults ? (
              <p className="text-xs text-slate-500">
                No SOP passages retrieved yet in this session.
              </p>
            ) : !ragResults.found ? (
              <p className="text-xs text-rose-700">
                No reliable SOP match found for &ldquo;{ragResults.query}&rdquo;.
              </p>
            ) : (
              <div className="space-y-2.5">
                {ragResults.passages.map((p) => (
                  <div
                    key={p.chunk_id}
                    className="rounded-lg border border-amber-200 bg-amber-50/50 p-3 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-slate-900">
                        {p.document_name} (Page {p.page_number})
                      </span>
                      <Badge tone="amber">Score {p.relevance_score}</Badge>
                    </div>
                    <p className="text-slate-700 mt-1">{p.content}</p>
                  </div>
                ))}

                {ragResults.related_incidents.map((inc) => (
                  <div
                    key={inc.incident_id}
                    className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs"
                  >
                    <span className="font-bold text-blue-700">
                      Past Ticket #{inc.incident_id} ({inc.source_system})
                    </span>
                    <p className="text-slate-700 mt-1">{inc.resolution_steps}</p>
                  </div>
                ))}
              </div>
            )}
          </Card>

          {/* Card 2: Live Inventory Check & Executed Enterprise Actions */}
          <Card className="p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-bold uppercase tracking-wider text-emerald-800 flex items-center gap-2">
                <Database className="h-4 w-4" />
                Executed Enterprise Actions &amp; Telemetry
              </h3>
              <span className="text-[11px] font-mono text-slate-500">
                Inv: {Math.round(latencies.inventory_latency_ms)} ms
              </span>
            </div>

            {inventoryResult && (
              <div className="rounded-lg border border-blue-200 bg-blue-50/60 p-3 text-xs">
                <div className="flex items-center gap-2 font-semibold text-blue-900">
                  <PackageCheck className="h-4 w-4" />
                  [READ] check_inventory
                </div>
                <p className="text-blue-950 mt-1">{inventoryResult.message}</p>
              </div>
            )}

            {executedResult && (
              <div
                className={`rounded-lg border p-3 text-xs space-y-1 ${
                  executedResult.executed
                    ? "border-emerald-300 bg-emerald-50 text-emerald-950"
                    : "border-rose-200 bg-rose-50 text-rose-900"
                }`}
              >
                <p className="font-bold">
                  {executedResult.executed ? "[WRITE EXECUTED]" : "[REJECTED]"}{" "}
                  {executedResult.message}
                </p>
                {executedResult.audit_hash && (
                  <p className="font-mono text-[11px] opacity-80 break-all">
                    Audit Hash: {executedResult.audit_hash}
                  </p>
                )}
              </div>
            )}

            <div className="space-y-1.5 pt-2 border-t border-slate-100">
              <p className="text-[11px] font-semibold text-slate-500 uppercase">
                Live Audit Stream
              </p>
              {auditEvents.length === 0 ? (
                <p className="text-xs text-slate-400">
                  Audit events appear here as tools execute.
                </p>
              ) : (
                auditEvents.map((ev) => (
                  <div
                    key={ev.audit_id}
                    className="rounded border border-slate-200 px-2.5 py-2 text-[11px] flex items-center justify-between gap-2"
                  >
                    <span className="truncate font-medium text-slate-700">
                      {ev.tools_invoked.join(", ")} · {ev.confirmation_status}
                    </span>
                    <span className="font-mono text-slate-500 shrink-0">
                      {Math.round(ev.total_latency_ms)} ms
                    </span>
                  </div>
                ))
              )}
            </div>
          </Card>
        </div>
      </div>

      <RecordedConversationsPanel />
    </div>
  );
}
