import { useQuery } from "@tanstack/react-query";
import { Download, History, MessageSquare, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { Badge, Button, Card } from "@/components/ui";
import { fieldpulseApi } from "@/services/fieldpulseApi";

export function RecordedConversationsPanel() {
  const [selectedSessionId, setSelectedSessionId] = useState<string | null>(null);

  const {
    data: sessions = [],
    isFetching: loadingSessions,
    refetch: refetchSessions,
  } = useQuery({
    queryKey: ["voice-sessions"],
    queryFn: fieldpulseApi.listVoiceSessions,
    refetchInterval: 15000,
  });

  useEffect(() => {
    if (!selectedSessionId && sessions.length > 0) {
      const preferred =
        sessions.find((s) => (s.message_count ?? 0) > 0) ?? sessions[0];
      setSelectedSessionId(preferred.session_id);
    }
  }, [sessions, selectedSessionId]);

  const { data: messages = [], isFetching: loadingMessages } = useQuery({
    queryKey: ["voice-session-messages", selectedSessionId],
    queryFn: () => fieldpulseApi.getVoiceSessionMessages(selectedSessionId!),
    enabled: Boolean(selectedSessionId),
  });

  const selectedSession =
    sessions.find((s) => s.session_id === selectedSessionId) ?? null;

  const exportTranscriptJson = () => {
    if (!selectedSession) return;
    const payload = {
      session: selectedSession,
      exported_at: new Date().toISOString(),
      messages,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${selectedSession.session_id}_transcript.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <Card className="p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <History className="h-4 w-4 text-indigo-600" />
            Recorded Voice Conversations Archive ({sessions.length})
          </h3>
          <p className="text-xs text-slate-500">
            Every live session turn, AI reply, and safety-gate system event is
            persisted for future audit and training review.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant="secondary"
            onClick={() => void refetchSessions()}
            disabled={loadingSessions}
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </Button>
          {selectedSession && messages.length > 0 && (
            <Button size="sm" variant="secondary" onClick={exportTranscriptJson}>
              <Download className="h-3.5 w-3.5" />
              Export JSON
            </Button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Session selector list */}
        <div className="lg:col-span-5 max-h-80 overflow-y-auto space-y-2 pr-1">
          {sessions.length === 0 ? (
            <p className="text-xs text-slate-500 py-4">
              No recorded voice sessions yet. Start a Live Voice session to
              record conversations.
            </p>
          ) : (
            sessions.map((sess) => {
              const isSelected = sess.session_id === selectedSessionId;
              return (
                <button
                  key={sess.session_id}
                  type="button"
                  onClick={() => setSelectedSessionId(sess.session_id)}
                  className={`w-full text-left rounded-lg border p-3 transition-colors cursor-pointer ${
                    isSelected
                      ? "border-blue-400 bg-blue-50/70"
                      : "border-slate-200 bg-slate-50/60 hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-slate-900 truncate">
                      {sess.session_id}
                    </span>
                    <Badge
                      tone={
                        sess.status === "active"
                          ? "emerald"
                          : sess.status === "error"
                            ? "rose"
                            : "slate"
                      }
                    >
                      {sess.status}
                    </Badge>
                  </div>
                  <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-600">
                    <span>
                      {sess.technician_id} · {sess.detected_language}
                      {sess.active_rack_id ? ` · ${sess.active_rack_id}` : ""}
                    </span>
                    <span className="font-mono text-slate-500">
                      {sess.message_count ?? 0} msgs
                    </span>
                  </div>
                  <p className="mt-1 text-[10px] font-mono text-slate-400">
                    {new Date(sess.started_at).toLocaleString()}
                  </p>
                </button>
              );
            })
          )}
        </div>

        {/* Selected conversation messages */}
        <div className="lg:col-span-7 rounded-lg border border-slate-200 bg-slate-50/40 p-3.5 max-h-80 overflow-y-auto space-y-2.5">
          {!selectedSession ? (
            <div className="h-full flex flex-col items-center justify-center text-xs text-slate-500 py-8">
              <MessageSquare className="h-5 w-5 text-slate-400 mb-1.5" />
              Select a recorded session to inspect its full transcript.
            </div>
          ) : loadingMessages ? (
            <p className="text-xs text-slate-500 py-4">Loading conversation messages...</p>
          ) : messages.length === 0 ? (
            <p className="text-xs text-slate-500 py-4">
              No speech or text turns were recorded for {selectedSession.session_id}.
            </p>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.message_id}
                className={`rounded-lg border p-2.5 text-xs ${
                  msg.was_interrupted
                    ? "border-rose-200 bg-rose-50 text-rose-900"
                    : msg.speaker === "ai"
                      ? "border-emerald-200 bg-emerald-50/70 text-emerald-950"
                      : msg.speaker === "system"
                        ? "border-slate-200 bg-white text-slate-700"
                        : "border-blue-200 bg-blue-50/70 text-slate-900"
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="font-bold uppercase tracking-wide text-[10px] flex items-center gap-1.5">
                    {msg.speaker === "technician"
                      ? `Technician (${msg.language})`
                      : msg.speaker === "ai"
                        ? "FieldPulse AI"
                        : msg.was_interrupted
                          ? "Interrupted / Barge-In"
                          : "System Event"}
                    {msg.is_read_back && (
                      <Badge tone="amber">Read-Back Gate</Badge>
                    )}
                  </span>
                  <span className="text-[10px] opacity-70 font-mono">
                    {new Date(msg.timestamp).toLocaleTimeString()}
                  </span>
                </div>
                <p className="leading-relaxed">{msg.text}</p>
              </div>
            ))
          )}
        </div>
      </div>
    </Card>
  );
}
