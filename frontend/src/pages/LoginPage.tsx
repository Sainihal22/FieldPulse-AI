import { zodResolver } from "@hookform/resolvers/zod";
import { ChevronDown, ChevronUp, KeyRound, Radio, ShieldCheck, UserCheck, Users } from "lucide-react";
import { useRef, useState } from "react";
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

const DEMO_TECH_ID = "TECH-101";

const OTHER_ROLE_PROFILES: ReadonlyArray<{
  technicianId: string;
  displayName: string;
  roleLabel: string;
  iconColor: string;
}> = [
  {
    technicianId: "INV-201",
    displayName: "Priya Sharma",
    roleLabel: "Inventory Manager",
    iconColor: "text-emerald-600",
  },
  {
    technicianId: "OPS-301",
    displayName: "Karan Mehta",
    roleLabel: "Operations Manager",
    iconColor: "text-amber-600",
  },
  {
    technicianId: "TECH-102",
    displayName: "Neha Kapoor",
    roleLabel: "Lead Engineer",
    iconColor: "text-indigo-600",
  },
  {
    technicianId: "TECH-103",
    displayName: "Arjun Malhotra",
    roleLabel: "Admin",
    iconColor: "text-rose-600",
  },
];

export function LoginPage() {
  const navigate = useNavigate();
  const setSession = useAuthStore((s) => s.setSession);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [activeLogin, setActiveLogin] = useState<string | null>(null);
  const [showOtherRoles, setShowOtherRoles] = useState(false);
  const [showCredentials, setShowCredentials] = useState(false);
  const loginInFlightRef = useRef(false);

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

  const isBusy = activeLogin !== null || isSubmitting;

  const onSubmit = async (values: LoginFormValues) => {
    if (loginInFlightRef.current) return;
    loginInFlightRef.current = true;
    setErrorMsg(null);
    setActiveLogin("credentials");
    try {
      const res = await fieldpulseApi.login(values.identifier, values.password);
      setSession(res.access_token, res.technician, res.expires_at);
      navigate("/");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      loginInFlightRef.current = false;
      setActiveLogin(null);
    }
  };

  const handleDemoLogin = async (techId: string) => {
    if (loginInFlightRef.current) return;
    loginInFlightRef.current = true;
    setErrorMsg(null);
    setActiveLogin(techId);
    try {
      const res = await fieldpulseApi.demoLogin(techId);
      setSession(res.access_token, res.technician, res.expires_at);
      navigate("/");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Demo login failed");
    } finally {
      loginInFlightRef.current = false;
      setActiveLogin(null);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-[#060d1f] via-[#0b1630] to-[#132247] flex items-center justify-center p-4 sm:p-6">
      <div className="max-w-4xl w-full grid md:grid-cols-2 gap-6 items-stretch">
        <div className="rounded-2xl border border-blue-500/20 bg-slate-900/60 p-6 sm:p-8 text-slate-100 flex flex-col justify-between backdrop-blur">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full bg-blue-500/15 border border-blue-400/30 px-3 py-1 text-xs font-semibold text-blue-300 mb-6">
              <Radio className="h-3.5 w-3.5" />
              Gemini Live API · Cross-Language RAG
            </div>
            <h1 className="text-3xl font-bold tracking-tight text-white">
              FieldPulse AI
            </h1>
            <p className="text-sm text-slate-300 mt-3 leading-relaxed">
              Multilingual real-time voice copilot connecting field engineers with
              technical documentation, regional spare-part stock, and role-governed
              work-order approvals.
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
                  Actionable repair guidance grounded in technical manuals,
                  incident reports, safety guides, and checklists by title.
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <ShieldCheck className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
                <span>
                  Role-based inventory governance and confirmation safety gate
                  before work orders or stock changes execute.
                </span>
              </li>
            </ul>
          </div>
          <p className="text-[11px] text-slate-400 mt-8">
            FieldPulse AI | Enterprise Field Support Console
          </p>
        </div>

        <Card className="p-6 sm:p-8 flex flex-col justify-between">
          <div>
            <h2 className="text-2xl font-bold text-slate-900">
              Welcome to FieldPulse AI
            </h2>
            <p className="text-xs font-medium text-slate-500 mt-1">
              Enterprise Voice &amp; Decision Support Console
            </p>

            {errorMsg && (
              <div
                role="alert"
                className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700"
              >
                {errorMsg}
              </div>
            )}

            <div className="mt-6 rounded-xl border border-blue-100 bg-blue-50/60 p-4">
              <Button
                type="button"
                variant="primary"
                size="lg"
                className="w-full"
                disabled={isBusy}
                onClick={() => handleDemoLogin(DEMO_TECH_ID)}
              >
                <UserCheck className="h-4 w-4" />
                {activeLogin === DEMO_TECH_ID ? "Entering Demo..." : "Enter Demo"}
              </Button>
              <p className="text-xs text-slate-600 mt-2.5 text-center">
                Explore FieldPulse AI instantly — no password required.
              </p>
              <p className="text-[11px] text-slate-500 mt-1 text-center">
                Default profile: Demo Technician · HYD Hub
              </p>
            </div>

            <div className="mt-5 pt-4 border-t border-slate-200">
              <button
                type="button"
                aria-expanded={showOtherRoles}
                onClick={() => setShowOtherRoles((prev) => !prev)}
                className="w-full flex items-center justify-between text-xs font-semibold text-slate-700 hover:text-slate-900 py-1 cursor-pointer"
              >
                <span className="flex items-center gap-2">
                  <Users className="h-4 w-4 text-slate-500" />
                  Explore Other Roles
                </span>
                {showOtherRoles ? (
                  <ChevronUp className="h-4 w-4 text-slate-400" />
                ) : (
                  <ChevronDown className="h-4 w-4 text-slate-400" />
                )}
              </button>

              {showOtherRoles && (
                <div className="mt-3 grid grid-cols-1 gap-2">
                  {OTHER_ROLE_PROFILES.map((profile) => (
                    <Button
                      key={profile.technicianId}
                      type="button"
                      variant="secondary"
                      className="justify-between"
                      disabled={isBusy}
                      onClick={() => handleDemoLogin(profile.technicianId)}
                    >
                      <span className="flex items-center gap-2 text-left">
                        <UserCheck className={`h-4 w-4 shrink-0 ${profile.iconColor}`} />
                        <span>
                          {profile.displayName} — {profile.roleLabel}
                        </span>
                      </span>
                      {activeLogin === profile.technicianId && (
                        <span className="text-[11px] text-slate-500">Logging in...</span>
                      )}
                    </Button>
                  ))}
                </div>
              )}
            </div>

            <div className="mt-4 pt-4 border-t border-slate-200">
              <button
                type="button"
                aria-expanded={showCredentials}
                onClick={() => setShowCredentials((prev) => !prev)}
                className="w-full flex items-center justify-between text-xs font-semibold text-slate-700 hover:text-slate-900 py-1 cursor-pointer"
              >
                <span className="flex items-center gap-2">
                  <KeyRound className="h-4 w-4 text-slate-500" />
                  Sign in with your credentials
                </span>
                {showCredentials ? (
                  <ChevronUp className="h-4 w-4 text-slate-400" />
                ) : (
                  <ChevronDown className="h-4 w-4 text-slate-400" />
                )}
              </button>

              {showCredentials && (
                <form onSubmit={handleSubmit(onSubmit)} className="mt-3 space-y-3.5">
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

                  <Button type="submit" className="w-full" disabled={isBusy}>
                    {activeLogin === "credentials" ? "Signing in..." : "Sign In"}
                  </Button>
                </form>
              )}
            </div>
          </div>

          <p className="text-[11px] text-slate-500 mt-6 pt-4 border-t border-slate-100 text-center">
            Need an account? Contact your FieldPulse administrator.
          </p>
        </Card>
      </div>
    </div>
  );
}
