import { zodResolver } from "@hookform/resolvers/zod";
import { Radio, ShieldCheck, UserCheck } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { z } from "zod";
import { Button, Card } from "@/components/ui";
import { fieldpulseApi } from "@/services/fieldpulseApi";
import { useAuthStore } from "@/store/authStore";

const loginSchema = z.object({
  identifier: z.string().min(2, "Enter technician ID or email"),
  password: z.string().min(4, "Password must be at least 4 characters"),
});

type LoginFormValues = z.infer<typeof loginSchema>;

export function LoginPage() {
  const navigate = useNavigate();
  const setSession = useAuthStore((s) => s.setSession);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [demoLoading, setDemoLoading] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: {
      identifier: "TECH-101",
      password: "",
    },
  });

  const onSubmit = async (values: LoginFormValues) => {
    setErrorMsg(null);
    try {
      const res = await fieldpulseApi.login(values.identifier, values.password);
      setSession(res.access_token, res.technician, res.expires_at);
      navigate("/");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Authentication failed");
    }
  };

  const handleDemoLogin = async (techId: string) => {
    setErrorMsg(null);
    setDemoLoading(techId);
    try {
      const res = await fieldpulseApi.demoLogin(techId);
      setSession(res.access_token, res.technician, res.expires_at);
      navigate("/");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Demo login failed");
    } finally {
      setDemoLoading(null);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-[#060d1f] via-[#0b1630] to-[#132247] flex items-center justify-center p-6">
      <div className="max-w-4xl w-full grid md:grid-cols-2 gap-6 items-stretch">
        <div className="rounded-2xl border border-blue-500/20 bg-slate-900/60 p-8 text-slate-100 flex flex-col justify-between backdrop-blur">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full bg-blue-500/15 border border-blue-400/30 px-3 py-1 text-xs font-semibold text-blue-300 mb-6">
              <Radio className="h-3.5 w-3.5" />
              Gemini Live API · Cross-Language RAG
            </div>
            <h1 className="text-3xl font-bold tracking-tight text-white">
              FieldPulse AI
            </h1>
            <p className="text-sm text-slate-300 mt-3 leading-relaxed">
              Voice-powered enterprise knowledge &amp; decision agent for field
              service engineers operating hands-busy in noisy data centers.
            </p>
            <ul className="mt-6 space-y-3 text-xs text-slate-300">
              <li className="flex items-start gap-2.5">
                <ShieldCheck className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
                <span>
                  Multilingual full-duplex voice across all global languages
                  with mid-sentence barge-in.
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <ShieldCheck className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
                <span>
                  Page-cited SOP PDF &amp; RCA ticket grounding (SOP-402 p.14,
                  INC-7712).
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <ShieldCheck className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
                <span>
                  Mandatory spoken read-back safety gate before work orders or
                  part reservations execute.
                </span>
              </li>
            </ul>
          </div>
          <p className="text-[11px] text-slate-400 mt-8">
            Team 404 – Not Found | Enterprise Field Support Console
          </p>
        </div>

        <Card className="p-8 flex flex-col justify-between">
          <div>
            <h2 className="text-xl font-bold text-slate-900">
              Technician Sign In
            </h2>
            <p className="text-xs text-slate-500 mt-1">
              Sign in with your technician credentials or use a seeded hackathon
              demo profile.
            </p>

            {errorMsg && (
              <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                {errorMsg}
              </div>
            )}

            <form onSubmit={handleSubmit(onSubmit)} className="mt-5 space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Technician ID or Email
                </label>
                <input
                  {...register("identifier")}
                  placeholder="TECH-101 or demo.tech@fieldpulse.ai"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
                />
                {errors.identifier && (
                  <p className="text-xs text-rose-600 mt-1">
                    {errors.identifier.message}
                  </p>
                )}
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Password
                </label>
                <input
                  type="password"
                  {...register("password")}
                  placeholder="Enter password"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
                />
                {errors.password && (
                  <p className="text-xs text-rose-600 mt-1">
                    {errors.password.message}
                  </p>
                )}
              </div>

              <Button type="submit" className="w-full" disabled={isSubmitting}>
                {isSubmitting ? "Signing in..." : "Sign In"}
              </Button>
            </form>
          </div>

          <div className="mt-6 pt-5 border-t border-slate-200">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2.5">
              Hackathon Seeded Demo Accounts
            </p>
            <div className="grid grid-cols-1 gap-2">
              <Button
                type="button"
                variant="secondary"
                className="justify-between"
                disabled={demoLoading !== null}
                onClick={() => handleDemoLogin("TECH-101")}
              >
                <span className="flex items-center gap-2">
                  <UserCheck className="h-4 w-4 text-blue-600" />
                  Demo Technician (TECH-101 · HYD)
                </span>
                <span className="text-[11px] text-slate-500">
                  {demoLoading === "TECH-101" ? "Logging in..." : "One-Click"}
                </span>
              </Button>
              <Button
                type="button"
                variant="secondary"
                className="justify-between"
                disabled={demoLoading !== null}
                onClick={() => handleDemoLogin("TECH-102")}
              >
                <span className="flex items-center gap-2">
                  <UserCheck className="h-4 w-4 text-indigo-600" />
                  Lead Engineer (Ananya Rao · TECH-102)
                </span>
                <span className="text-[11px] text-slate-500">
                  {demoLoading === "TECH-102" ? "Logging in..." : "Lead Role"}
                </span>
              </Button>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
