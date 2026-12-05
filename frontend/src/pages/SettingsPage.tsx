import { useQuery } from "@tanstack/react-query";
import { Cloud, Cpu, Database, Shield } from "lucide-react";
import { Badge, Card } from "@/components/ui";
import { fieldpulseApi } from "@/services/fieldpulseApi";
import { useAuthStore } from "@/store/authStore";

export function SettingsPage() {
  const technician = useAuthStore((s) => s.technician);
  const { data: health } = useQuery({
    queryKey: ["health"],
    queryFn: fieldpulseApi.health,
  });

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h2 className="text-2xl font-bold text-slate-900">
          Platform Settings &amp; Cloud Adapter Status
        </h2>
        <p className="text-sm text-slate-500">
          Active Stage 1 / Stage 2 backend adapters, Gemini Live model
          configuration, and technician session details.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <Card className="p-5 space-y-3">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Shield className="h-4 w-4 text-blue-600" />
            Authenticated Technician Session
          </h3>
          <dl className="space-y-2 text-xs">
            <div className="flex justify-between">
              <dt className="text-slate-500">Name</dt>
              <dd className="font-semibold text-slate-900">{technician?.name}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Technician ID</dt>
              <dd className="font-mono text-slate-900">{technician?.technician_id}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Role</dt>
              <dd><Badge tone="blue">{technician?.role}</Badge></dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Assigned Hub</dt>
              <dd className="font-semibold">{technician?.assigned_hub}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Languages</dt>
              <dd>{technician?.preferred_languages.join(", ")}</dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="text-slate-500 shrink-0">Voice Auto-Detection</dt>
              <dd className="text-right text-slate-700">
                English, Hindi, Hinglish, Nepali, Nepali-English, Telugu-English
              </dd>
            </div>
          </dl>
        </Card>

        <Card className="p-5 space-y-3">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Cloud className="h-4 w-4 text-indigo-600" />
            Active Backend Adapters
          </h3>
          <dl className="space-y-2 text-xs">
            <div className="flex justify-between items-center">
              <dt className="text-slate-500 flex items-center gap-1.5">
                <Database className="h-3.5 w-3.5" /> Database Adapter
              </dt>
              <dd><Badge tone="indigo">{health?.adapters.database ?? "..."}</Badge></dd>
            </div>
            <div className="flex justify-between items-center">
              <dt className="text-slate-500">RAG Adapter</dt>
              <dd><Badge tone="indigo">{health?.adapters.rag ?? "..."}</Badge></dd>
            </div>
            <div className="flex justify-between items-center">
              <dt className="text-slate-500">Storage Adapter</dt>
              <dd><Badge tone="indigo">{health?.adapters.storage ?? "..."}</Badge></dd>
            </div>
            <div className="flex justify-between items-center">
              <dt className="text-slate-500 flex items-center gap-1.5">
                <Cpu className="h-3.5 w-3.5" /> Gemini Live Model
              </dt>
              <dd className="font-mono text-slate-800">
                {health?.adapters.gemini_live_model ?? "gemini-3.8-live"}
              </dd>
            </div>
            <div className="flex justify-between items-center">
              <dt className="text-slate-500">Gemini API Key</dt>
              <dd>
                <Badge tone={health?.adapters.gemini_configured ? "emerald" : "amber"}>
                  {health?.adapters.gemini_configured ? "Configured" : "Not Set (.env)"}
                </Badge>
              </dd>
            </div>
          </dl>
        </Card>
      </div>
    </div>
  );
}
