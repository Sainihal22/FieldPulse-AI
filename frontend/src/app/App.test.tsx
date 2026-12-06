import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { alignPcm16Buffer } from "@/audio/pcmWorklets";
import { useAuthStore } from "@/store/authStore";

const audioMocks = vi.hoisted(() => ({
  startCapture: vi.fn().mockResolvedValue(undefined),
  stopCapture: vi.fn().mockResolvedValue(undefined),
  enqueuePlayback24k: vi.fn().mockResolvedValue(undefined),
  flushPlayback: vi.fn(),
  close: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("@/audio/pcmWorklets", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/audio/pcmWorklets")>();
  return {
    ...actual,
    createAudioDuplexController: () => audioMocks,
  };
});

function seedAuthSession() {
  useAuthStore.getState().setSession(
    "test-jwt",
    {
      technician_id: "TECH-101",
      name: "Demo Technician",
      email: "demo.tech@fieldpulse.ai",
      role: "technician",
      assigned_hub: "HYD",
      preferred_languages: ["Hinglish"],
      is_active: true,
      created_at: new Date().toISOString(),
    },
    new Date(Date.now() + 3600_000).toISOString(),
  );
}

describe("FieldPulse AI Frontend Application", () => {
  beforeEach(() => {
    useAuthStore.getState().clearSession();
    window.history.pushState({}, "", "/");
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows simplified welcome sign-in initially, keeps secondary sections collapsed, and handles credential validation and login", async () => {
    let loginAttempt = 0;
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/auth/login")) {
        loginAttempt += 1;
        if (loginAttempt === 1) {
          return Promise.resolve({
            ok: false,
            status: 401,
            statusText: "Unauthorized",
            json: async () => ({ message: "Invalid technician ID/email or password" }),
          });
        }
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            access_token: "cred-jwt",
            token_type: "bearer",
            expires_at: new Date(Date.now() + 3600_000).toISOString(),
            technician: {
              technician_id: "TECH-101",
              name: "Demo Technician",
              email: "demo.tech@fieldpulse.ai",
              role: "technician",
              assigned_hub: "HYD",
              preferred_languages: ["Hinglish", "English"],
              is_active: true,
              created_at: new Date().toISOString(),
            },
          }),
        });
      }
      if (url.includes("/dashboard/summary")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            total_work_orders: 1,
            open_work_orders: 0,
            completed_work_orders: 1,
            pending_confirmations: 0,
            available_spare_parts: 27,
            low_stock_components: 2,
            active_voice_sessions: 0,
            avg_ai_response_latency_ms: 410,
            voice_session_status: "Standby",
            work_orders_by_status: [],
            inventory_by_part: [],
          }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => ({
          recent_activities: [],
          recent_incidents: [],
          latency_series: [],
        }),
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    expect(screen.getByText(/Welcome to FieldPulse AI/i)).toBeInTheDocument();
    expect(screen.getByText(/Enterprise Voice & Decision Support Console/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Enter Demo/i })).toBeInTheDocument();
    expect(
      screen.getByText(/Explore FieldPulse AI instantly — no password required\./i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Need an account\? Contact your FieldPulse administrator\./i),
    ).toBeInTheDocument();

    // Secondary sections start collapsed
    const otherRolesToggle = screen.getByRole("button", { name: /Explore Other Roles/i });
    const credentialsToggle = screen.getByRole("button", {
      name: /Sign in with your credentials/i,
    });
    expect(otherRolesToggle).toHaveAttribute("aria-expanded", "false");
    expect(credentialsToggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("button", { name: /Inventory Manager/i })).not.toBeInTheDocument();
    expect(screen.queryByPlaceholderText(/Enter password/i)).not.toBeInTheDocument();

    // Expanding Explore Other Roles reveals fictional display names + clean role labels
    fireEvent.click(otherRolesToggle);
    expect(otherRolesToggle).toHaveAttribute("aria-expanded", "true");
    expect(
      screen.getByRole("button", { name: /Priya Sharma — Inventory Manager/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Karan Mehta — Operations Manager/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Neha Kapoor — Lead Engineer/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Arjun Malhotra — Admin/i }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Add & Edit Stock/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Manage & Approve/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Lead Role/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Full Admin/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Meera Nair|Vikram Sethi|Ananya Rao|Arjun Verma/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/TECH-102/)).not.toBeInTheDocument();
    expect(screen.queryByText(/TECH-103/)).not.toBeInTheDocument();

    // Expanding credential login reveals the existing form and validation
    fireEvent.click(credentialsToggle);
    expect(credentialsToggle).toHaveAttribute("aria-expanded", "true");

    fireEvent.change(screen.getByPlaceholderText(/Enter password/i), {
      target: { value: "12" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Sign In$/i }));
    expect(
      await screen.findByText(/Password must be at least 4 characters/i),
    ).toBeInTheDocument();

    // Valid format triggers /auth/login and displays backend error message
    fireEvent.change(screen.getByPlaceholderText(/Enter password/i), {
      target: { value: "wrongpass" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Sign In$/i }));

    expect(
      await screen.findByText(/Invalid technician ID\/email or password/i),
    ).toBeInTheDocument();

    // Retry with valid credentials succeeds and navigates to Dashboard
    fireEvent.change(screen.getByPlaceholderText(/Enter password/i), {
      target: { value: "FieldPulse@2026" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Sign In$/i }));

    await waitFor(() => {
      expect(screen.getByText(/Operations Dashboard/i)).toBeInTheDocument();
    });
    const loginCalls = fetchMock.mock.calls.filter(([url]) =>
      String(url).includes("/auth/login"),
    );
    expect(loginCalls).toHaveLength(2);
    expect(JSON.parse(String(loginCalls[1][1].body))).toEqual({
      identifier: "TECH-101",
      password: "FieldPulse@2026",
    });
  });

  it("supports Enter Demo with TECH-101, prevents duplicate requests, shares loading state, and shows demo errors", async () => {
    let resolveDemoLogin!: (value: unknown) => void;
    const demoFetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/auth/demo-login")) {
        return new Promise((resolve) => {
          resolveDemoLogin = resolve;
        });
      }
      if (url.includes("/dashboard/summary")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            total_work_orders: 1,
            open_work_orders: 0,
            completed_work_orders: 1,
            pending_confirmations: 0,
            available_spare_parts: 27,
            low_stock_components: 2,
            active_voice_sessions: 0,
            avg_ai_response_latency_ms: 410,
            voice_session_status: "Standby",
            work_orders_by_status: [],
            inventory_by_part: [],
          }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => ({
          recent_activities: [],
          recent_incidents: [],
          latency_series: [],
        }),
      });
    });
    vi.stubGlobal("fetch", demoFetchMock);

    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: /Explore Other Roles/i }));
    fireEvent.click(screen.getByRole("button", { name: /Sign in with your credentials/i }));

    const enterDemoBtn = screen.getByRole("button", { name: /Enter Demo/i });
    fireEvent.click(enterDemoBtn);
    fireEvent.click(enterDemoBtn);

    // Duplicate click is ignored and all login actions are disabled under shared loading state
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Entering Demo\.\.\./i })).toBeDisabled();
    });
    expect(screen.getByRole("button", { name: /Inventory Manager/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /^Sign In$/i })).toBeDisabled();

    const demoCalls = demoFetchMock.mock.calls.filter(([url]) =>
      String(url).includes("/auth/demo-login"),
    );
    expect(demoCalls).toHaveLength(1);
    expect(JSON.parse(String(demoCalls[0][1].body))).toEqual({
      technician_id: "TECH-101",
    });

    // Resolve with error first to verify demo login error display
    await act(async () => {
      resolveDemoLogin({
        ok: false,
        status: 503,
        statusText: "Service Unavailable",
        json: async () => ({ message: "Demo service temporarily unavailable" }),
      });
    });
    expect(
      await screen.findByText(/Demo service temporarily unavailable/i),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Enter Demo/i })).not.toBeDisabled();

    // Retry Enter Demo and succeed -> navigates to Operations Dashboard
    fireEvent.click(screen.getByRole("button", { name: /Enter Demo/i }));
    await act(async () => {
      resolveDemoLogin({
        ok: true,
        status: 200,
        json: async () => ({
          access_token: "test-jwt",
          token_type: "bearer",
          expires_at: new Date(Date.now() + 3600_000).toISOString(),
          technician: {
            technician_id: "TECH-101",
            name: "Demo Technician",
            email: "demo.tech@fieldpulse.ai",
            role: "technician",
            assigned_hub: "HYD",
            preferred_languages: ["Hinglish", "English"],
            is_active: true,
            created_at: new Date().toISOString(),
          },
        }),
      });
    });

    await waitFor(() => {
      expect(screen.getByText(/Operations Dashboard/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Demo Technician/i)).toBeInTheDocument();
  });

  it("maps Explore Other Roles display names to existing backend account IDs", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 500,
      statusText: "Error",
      json: async () => ({ message: "Demo login test probe" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: /Explore Other Roles/i }));

    const expectedMappings: Array<[RegExp, string]> = [
      [/Priya Sharma — Inventory Manager/i, "INV-201"],
      [/Karan Mehta — Operations Manager/i, "OPS-301"],
      [/Neha Kapoor — Lead Engineer/i, "TECH-102"],
      [/Arjun Malhotra — Admin/i, "TECH-103"],
    ];

    for (const [labelRegex, expectedId] of expectedMappings) {
      fireEvent.click(screen.getByRole("button", { name: labelRegex }));
      await waitFor(() => {
        const calls = fetchMock.mock.calls.filter(([url]) =>
          String(url).includes("/auth/demo-login"),
        );
        const lastBody = JSON.parse(String(calls[calls.length - 1][1].body));
        expect(lastBody).toEqual({ technician_id: expectedId });
      });
    }
  });

  it("renders Live Voice Console split-screen panels and states", async () => {
    seedAuthSession();
    window.history.pushState({}, "", "/voice");

    render(<App />);
    expect(
      await screen.findByText(/Live Voice Session & Interruption Log/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/Retrieved English Enterprise Sources/i)).toBeInTheDocument();
    expect(screen.getByText(/Executed Enterprise Actions & Telemetry/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Start Voice Session/i })).toBeInTheDocument();
  });

  it("renders pending confirmation queue and executes confirm API in Work Orders", async () => {
    seedAuthSession();
    window.history.pushState({}, "", "/work-orders");

    let confirmed = false;
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string) => {
        if (url.includes("/actions/ACT-9842/confirm")) {
          confirmed = true;
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({
              executed: true,
              work_order_id: "WO-9842",
              message: "Work order WO-9842 created",
            }),
          });
        }
        if (url.includes("/actions")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () =>
              confirmed
                ? []
                : [
                    {
                      action_id: "ACT-9842",
                      session_id: "SESS-1",
                      technician_id: "TECH-101",
                      action_type: "create_work_order_and_reserve",
                      payload: {},
                      payload_hash: "sha256:abc",
                      read_back_summary:
                        "I identified Rack 6. Confirm WO-9842 and reserve 1x PSU-750W?",
                      status: "PENDING",
                      idempotency_key: "k1",
                      created_at: new Date().toISOString(),
                      expires_at: new Date(Date.now() + 60_000).toISOString(),
                      resolved_at: null,
                      resolution_source: null,
                    },
                  ],
          });
        }
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => [],
        });
      }),
    );

    render(<App />);
    expect(
      await screen.findByText(/Pending Voice Confirmation Queue/i),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Confirm & Execute/i }));

    await waitFor(() => {
      expect(confirmed).toBe(true);
    });
  });

  it("keeps sidebar fixed and stationary while main content scrolls independently across tabs", async () => {
    seedAuthSession();
    window.history.pushState({}, "", "/inventory");

    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string) => {
        if (url.includes("/dashboard/summary")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({
              total_work_orders: 1,
              open_work_orders: 0,
              completed_work_orders: 1,
              pending_confirmations: 0,
              available_spare_parts: 27,
              low_stock_components: 2,
              active_voice_sessions: 0,
              avg_ai_response_latency_ms: 410,
              voice_session_status: "Standby",
              work_orders_by_status: [],
              inventory_by_part: [],
            }),
          });
        }
        if (url.includes("/dashboard/activity")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({
              recent_activities: [],
              recent_incidents: [],
              latency_series: [],
            }),
          });
        }
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => [],
        });
      }),
    );

    render(<App />);

    const invHeading = await screen.findByText(/Spare-Part Inventory Management/i);
    expect(invHeading).toBeInTheDocument();

    const sidebar = screen.getByRole("complementary", { name: /Primary Navigation/i });
    const main = screen.getByRole("main");

    expect(sidebar).toHaveClass("fixed", "top-0", "left-0", "h-screen", "w-64", "md:translate-x-0");
    expect(sidebar).toHaveClass("-translate-x-full");
    expect(main).toHaveClass("flex-1", "min-h-0", "overflow-y-auto", "overflow-x-hidden");
    expect(main.parentElement).toHaveClass("h-screen", "md:pl-64");

    // Scroll Inventory main area independently without affecting sidebar
    main.scrollTop = 240;
    expect(main.scrollTop).toBe(240);
    expect(sidebar).toHaveClass("top-0", "left-0");

    // Mobile drawer toggle opens and closes sidebar without covering desktop layout
    fireEvent.click(screen.getByRole("button", { name: /Open navigation menu/i }));
    expect(sidebar).toHaveClass("translate-x-0");
    fireEvent.click(screen.getByRole("button", { name: /Close navigation menu/i }));
    expect(sidebar).toHaveClass("-translate-x-full");

    // Switch tab to Knowledge Base and verify active highlighting + stationary sidebar node
    const kbLink = screen.getByRole("link", { name: /Knowledge Base/i });
    const invLink = screen.getByRole("link", { name: /Inventory/i });
    expect(invLink).toHaveClass("bg-blue-600", "text-white");

    fireEvent.click(kbLink);
    expect(
      await screen.findByText(/Enterprise Knowledge Base & Cross-Language RAG/i),
    ).toBeInTheDocument();
    expect(screen.getByRole("complementary", { name: /Primary Navigation/i })).toBe(sidebar);
    expect(kbLink).toHaveClass("bg-blue-600", "text-white");
    expect(invLink).not.toHaveClass("bg-blue-600");

    // Independent scroll on second long page resets on navigation and scrolls independently
    expect(main.scrollTop).toBe(0);
    main.scrollTop = 180;
    expect(main.scrollTop).toBe(180);
  });

  it("guards odd-length PCM16 buffers without throwing and carries trailing byte", () => {
    // 5-byte chunk: two Int16 samples [1, 2] plus trailing 0x34
    const oddFive = new Uint8Array([0x01, 0x00, 0x02, 0x00, 0x34]).buffer;
    const res1 = alignPcm16Buffer(oddFive, null);
    expect(res1.alignedBuffer).not.toBeNull();
    expect(new Int16Array(res1.alignedBuffer!)).toEqual(new Int16Array([1, 2]));
    expect(res1.nextCarryByte).toBe(0x34);

    // 1-byte chunk: held in carry byte with no Int16Array crash
    const single = new Uint8Array([0x55]).buffer;
    const res2 = alignPcm16Buffer(single, null);
    expect(res2.alignedBuffer).toBeNull();
    expect(res2.nextCarryByte).toBe(0x55);

    // Next 1-byte chunk completes the Int16 sample (0x55 + 0x01 => 0x0155)
    const nextByte = new Uint8Array([0x01]).buffer;
    const res3 = alignPcm16Buffer(nextByte, res2.nextCarryByte);
    expect(res3.alignedBuffer).not.toBeNull();
    expect(new Int16Array(res3.alignedBuffer!)).toEqual(new Int16Array([0x0155]));
    expect(res3.nextCarryByte).toBeNull();
  });

  it("handles voice WS lifecycle, language ref, backend events, audio_stream_end, and HTTP errors", async () => {
    seedAuthSession();
    window.history.pushState({}, "", "/voice");

    class MockWebSocket {
      static CONNECTING = 0;
      static OPEN = 1;
      static CLOSING = 2;
      static CLOSED = 3;
      static instances: MockWebSocket[] = [];

      url: string;
      binaryType = "blob";
      readyState = MockWebSocket.CONNECTING;
      sent: string[] = [];
      closeCalls = 0;
      onopen: ((ev: Event) => void) | null = null;
      onmessage: ((ev: MessageEvent) => void) | null = null;
      onerror: ((ev: Event) => void) | null = null;
      onclose: ((ev: CloseEvent) => void) | null = null;

      constructor(url: string) {
        this.url = url;
        MockWebSocket.instances.push(this);
      }

      send(data: string | ArrayBuffer) {
        if (typeof data === "string") this.sent.push(data);
      }

      close() {
        this.closeCalls += 1;
        this.readyState = MockWebSocket.CLOSED;
      }

      emitOpen() {
        this.readyState = MockWebSocket.OPEN;
        this.onopen?.(new Event("open"));
      }

      emitJson(payload: Record<string, unknown>) {
        this.onmessage?.(new MessageEvent("message", { data: JSON.stringify(payload) }));
      }
    }

    vi.stubGlobal("WebSocket", MockWebSocket);
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 409,
        statusText: "Conflict",
        json: async () => ({ message: "Pending action ACT-HTTP-FAIL has expired" }),
      }),
    );

    render(<App />);
    const startBtn = await screen.findByRole("button", { name: /Start Voice Session/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    expect(MockWebSocket.instances).toHaveLength(1);
    const ws1 = MockWebSocket.instances[0];
    await act(async () => {
      ws1.emitOpen();
      ws1.emitJson({ type: "session_ready", session_id: "SESS-1", model: "gemini-3.8-live" });
      ws1.emitJson({ type: "ui_state", state: "listening" });
      ws1.emitJson({ type: "language_detected", language: "English" });
      ws1.emitJson({ type: "output_transcript", text: "Checking Rack 6 now." });
    });

    // Stale closure fixed: latest language (English) appears on subsequent events
    expect(screen.getByText(/AI Latency: 0 ms \| English/i)).toBeInTheDocument();
    expect(screen.getByText("Checking Rack 6 now.")).toBeInTheDocument();

    // Recoverable error shows notice without switching UI state to "Error"
    await act(async () => {
      ws1.emitJson({
        type: "error",
        code: "INVALID_JSON",
        message: "Malformed JSON control frame",
        recoverable: true,
      });
    });
    expect(screen.getAllByText("Malformed JSON control frame").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/Listening \(16kHz\/24kHz PCM\)/i)).toHaveLength(2);

    // Pending action cleared by proposals_superseded and tool_call_cancelled
    const samplePending = {
      action_id: "ACT-WS-1",
      session_id: "SESS-1",
      technician_id: "TECH-101",
      action_type: "create_work_order_and_reserve",
      payload: {},
      payload_hash: "sha256:123",
      read_back_summary: "Confirm WO for Rack 6?",
      status: "PENDING",
      idempotency_key: "k-ws-1",
      created_at: new Date().toISOString(),
      expires_at: new Date(Date.now() + 60_000).toISOString(),
      resolved_at: null,
      resolution_source: null,
    };

    await act(async () => {
      ws1.emitJson({ type: "pending_action", data: samplePending });
    });
    expect(screen.getByText(/Mandatory Read-Back Confirmation Gate/i)).toBeInTheDocument();

    await act(async () => {
      ws1.emitJson({ type: "proposals_superseded", count: 1 });
    });
    expect(screen.queryByText(/Mandatory Read-Back Confirmation Gate/i)).not.toBeInTheDocument();

    await act(async () => {
      ws1.emitJson({ type: "pending_action", data: samplePending });
      ws1.emitJson({ type: "tool_call_cancelled", ids: ["call-9"] });
    });
    expect(audioMocks.flushPlayback).toHaveBeenCalled();
    expect(screen.queryByText(/Mandatory Read-Back Confirmation Gate/i)).not.toBeInTheDocument();
    expect(screen.getByText(/Cancelled pending tool call\(s\) \(call-9\)/i)).toBeInTheDocument();

    // go_away and session_resumption_fallback events
    await act(async () => {
      ws1.emitJson({ type: "go_away", time_left: "30s" });
    });
    expect(screen.getAllByText(/Gemini Live session expiring soon \(30s\)/i).length).toBeGreaterThanOrEqual(1);

    await act(async () => {
      ws1.emitJson({
        type: "session_resumption_fallback",
        message: "Previous session could not be resumed; started a clean session.",
      });
    });
    expect(
      screen.getAllByText(/Previous session could not be resumed; started a clean session\./i).length,
    ).toBeGreaterThanOrEqual(1);

    // Stop sends audio_stream_end before end_session and closes socket
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /^Stop$/i }));
    });
    expect(ws1.sent).toEqual([
      JSON.stringify({ type: "audio_stream_end" }),
      JSON.stringify({ type: "end_session" }),
    ]);
    expect(ws1.closeCalls).toBe(1);

    // Rapid reconnect: double-click Start Voice Session while ws2 is still connecting -> closes ws2
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /Start Voice Session/i }));
    });
    const ws2 = MockWebSocket.instances[1];
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /Start Voice Session/i }));
    });
    expect(ws2.closeCalls).toBe(1);
    const ws3 = MockWebSocket.instances[2];
    await act(async () => {
      ws3.emitOpen();
      ws3.emitJson({ type: "session_ready", session_id: "SESS-3", model: "gemini-3.8-live" });
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /^Stop$/i }));
    });
    expect(ws3.sent).toContain(JSON.stringify({ type: "audio_stream_end" }));

    // HTTP confirm and reject fallback failures surface error and preserve pending card
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /Start Voice Session/i }));
    });
    const ws4 = MockWebSocket.instances[3];
    await act(async () => {
      ws4.emitOpen();
      ws4.emitJson({
        type: "pending_action",
        data: { ...samplePending, action_id: "ACT-HTTP-FAIL" },
      });
      // Close WS cleanly so handleConfirm / handleReject take the HTTP fallback path
      ws4.readyState = MockWebSocket.CLOSED;
      ws4.onclose?.(new CloseEvent("close"));
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /Confirm & Execute Write/i }));
    });
    expect(
      await screen.findByText(/Pending action ACT-HTTP-FAIL has expired/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/Mandatory Read-Back Confirmation Gate/i)).toBeInTheDocument();

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /Reject Proposal/i }));
    });
    expect(
      await screen.findByText(/Pending action ACT-HTTP-FAIL has expired/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/Mandatory Read-Back Confirmation Gate/i)).toBeInTheDocument();
  });

  it("navigates and applies target filters when Dashboard KPI cards are clicked", async () => {
    seedAuthSession();
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/dashboard/summary")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            total_work_orders: 3,
            open_work_orders: 2,
            completed_work_orders: 1,
            pending_confirmations: 0,
            available_spare_parts: 27,
            low_stock_components: 2,
            active_voice_sessions: 0,
            avg_ai_response_latency_ms: 410,
            voice_session_status: "Standby",
            active_hubs_count: 6,
            total_units_consumed: 9,
            top_used_part: "PSU-750W",
            top_used_part_units: 5,
            top_consumed_products: [
              {
                part_id: "PSU-750W",
                part_name: "750W Platinum PSU",
                units_used: 5,
                work_order_count: 3,
                completed_units: 3,
                active_units: 2,
                primary_hub: "HYD",
              },
            ],
            demand_by_city: [
              {
                hub: "MAA",
                city: "Chennai",
                work_orders: 2,
                units_consumed: 4,
                inventory_parts: 2,
                available_units: 10,
                low_stock_parts: 1,
              },
            ],
            work_orders_by_status: [],
            inventory_by_part: [],
          }),
        });
      }
      if (url.includes("/work-orders")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => [
            {
              work_order_id: "WO-OPEN",
              technician_id: "TECH-101",
              rack_id: "Rack 2",
              asset_id: "AST-1",
              issue_description: "PSU fault",
              diagnosed_issue: "PSU fault",
              recommended_action: "Replace",
              required_spare_part: "PSU-750W",
              quantity: 1,
              warehouse: "HYD",
              status: "in_progress",
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
            },
            {
              work_order_id: "WO-DONE",
              technician_id: "TECH-101",
              rack_id: "Rack 3",
              asset_id: "AST-2",
              issue_description: "Optic swap",
              diagnosed_issue: "Optic fault",
              recommended_action: "Replace",
              required_spare_part: "SFP28-25G-SR",
              quantity: 1,
              warehouse: "HYD",
              status: "completed",
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
            },
          ],
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => [],
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);

    const openKpiLink = await screen.findByRole("link", { name: /Open Work Orders/i });
    fireEvent.click(openKpiLink);

    expect(await screen.findByText(/Work Order Management/i)).toBeInTheDocument();
    expect(window.location.pathname).toBe("/work-orders");
    expect(window.location.search).toBe("?status=active");
    expect(await screen.findByText("WO-OPEN")).toBeInTheDocument();
    expect(screen.queryByText("WO-DONE")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("link", { name: /^Dashboard$/i }));
    const lowStockLink = await screen.findByRole("link", { name: /Low-Stock Components/i });
    fireEvent.click(lowStockLink);

    expect(await screen.findByText(/Spare-Part Inventory Management/i)).toBeInTheDocument();
    expect(window.location.pathname).toBe("/inventory");
    expect(window.location.search).toBe("?low_stock=true");
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/inventory?low_stock_only=true"),
        expect.anything(),
      );
    });

    fireEvent.click(screen.getByRole("link", { name: /^Dashboard$/i }));
    expect(await screen.findByText(/Most Used Spare Parts/i)).toBeInTheDocument();
    expect(screen.getByText(/Onboarded Regional City Hubs/i)).toBeInTheDocument();
    const topProductLink = await screen.findByRole("link", { name: /Most Used Product/i });
    fireEvent.click(topProductLink);
    expect(await screen.findByText(/Spare-Part Inventory Management/i)).toBeInTheDocument();
    expect(window.location.search).toBe("?part=PSU-750W");
  });

  it("renders distinct role capabilities on InventoryPage for Technician, Inventory Manager, and Operations Manager", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string) => {
        if (url.includes("/inventory/report")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({
              total_skus: 1,
              total_available_units: 4,
              total_reserved_units: 0,
              total_low_stock: 0,
              recent_movements_count: 1,
              warehouses: [
                {
                  warehouse: "HYD",
                  city: "Hyderabad",
                  total_skus: 1,
                  available_units: 4,
                  reserved_units: 0,
                  low_stock_count: 0,
                },
              ],
            }),
          });
        }
        if (url.includes("/inventory/transactions")) {
          return Promise.resolve({ ok: true, status: 200, json: async () => [] });
        }
        if (url.includes("/inventory")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => [
              {
                part_id: "PSU-750W",
                part_name: "750W Platinum PSU",
                part_description: "Hot-plug PSU",
                hardware_compatibility: ["Dell PowerEdge R750"],
                warehouse_location: "HYD",
                available_quantity: 4,
                reserved_quantity: 0,
                minimum_stock_level: 2,
                is_low_stock: false,
                last_updated: new Date().toISOString(),
              },
            ],
          });
        }
        if (url.includes("/actions")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => [
              {
                action_id: "ACT-ADJ-1",
                session_id: "UI-STOCK-APPROVAL",
                technician_id: "INV-201",
                action_type: "stock_adjustment",
                payload: { part_id: "PSU-750W", delta_available: -1 },
                payload_hash: "sha256:xyz",
                read_back_summary: "Stock discrepancy proposal for PSU-750W (-1)",
                status: "PENDING",
                idempotency_key: "k-adj-1",
                created_at: new Date().toISOString(),
                expires_at: new Date(Date.now() + 60_000).toISOString(),
                resolved_at: null,
                resolution_source: null,
              },
            ],
          });
        }
        if (url.includes("/technicians")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => [
              {
                technician_id: "INV-201",
                name: "Meera Nair",
                email: "meera.inv@fieldpulse.ai",
                role: "inventory_manager",
                assigned_hub: "HYD",
                preferred_languages: ["English"],
                is_active: true,
                created_at: new Date().toISOString(),
              },
            ],
          });
        }
        return Promise.resolve({ ok: true, status: 200, json: async () => [] });
      }),
    );

    // 1. Field Technician: read & request only, no manager-only actions or Manage Inventory Managers
    seedAuthSession();
    window.history.pushState({}, "", "/inventory");
    const { unmount } = render(<App />);
    expect(await screen.findByText(/Field Technician \(Read & Request\)/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Ask AI to Check Stock/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Voice Product Entry/i })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /Request Part/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Manual Entry/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Import CSV \/ Excel/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /ERP Sync/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/Manage Inventory Managers/i)).not.toBeInTheDocument();
    unmount();

    // 2. Inventory Manager: can bring stock in (Manual/CSV/ERP) & edit stock, cannot manage inventory managers
    useAuthStore.getState().setSession(
      "test-inv-jwt",
      {
        technician_id: "INV-201",
        name: "Meera Nair",
        email: "meera.inv@fieldpulse.ai",
        role: "inventory_manager",
        assigned_hub: "HYD",
        preferred_languages: ["English"],
        is_active: true,
        created_at: new Date().toISOString(),
      },
      new Date(Date.now() + 3600_000).toISOString(),
    );
    const { unmount: unmountInv } = render(<App />);
    expect(await screen.findByText(/Inventory Manager \(Add & Edit Stock\)/i)).toBeInTheDocument();
    const manualBtn = screen.getByRole("button", { name: /Manual Entry/i });
    expect(manualBtn).toBeInTheDocument();
    fireEvent.click(manualBtn);
    expect(await screen.findByRole("button", { name: /CSV \/ Excel Import/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /External ERP Sync/i })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /Edit Stock/i })).toBeInTheDocument();
    expect(screen.queryByText(/Manage Inventory Managers/i)).not.toBeInTheDocument();
    unmountInv();

    // 3. Operations Manager: approves adjustments, views all warehouses & manages managers
    useAuthStore.getState().setSession(
      "test-ops-jwt",
      {
        technician_id: "OPS-301",
        name: "Vikram Sethi",
        email: "vikram.ops@fieldpulse.ai",
        role: "operations_manager",
        assigned_hub: "HYD",
        preferred_languages: ["English"],
        is_active: true,
        created_at: new Date().toISOString(),
      },
      new Date(Date.now() + 3600_000).toISOString(),
    );
    render(<App />);
    expect(await screen.findByText(/^Operations Manager$/i)).toBeInTheDocument();
    expect(screen.queryByText(/Operations Manager \/ Admin/i)).not.toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { name: /Approve Stock Adjustments/i }),
    ).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /Approve Adjustment/i })).toBeInTheDocument();
    expect(await screen.findByText(/All Warehouses & Inventory Health Report/i)).toBeInTheDocument();
    expect(await screen.findByText(/Manage Inventory Managers & Hub Personnel/i)).toBeInTheDocument();
  });

  it("displays hub stock totals, yellow low-stock warning banner, provenance note, and consolidated action bar on InventoryPage", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string) => {
        if (url.includes("/inventory/transactions")) {
          return Promise.resolve({ ok: true, status: 200, json: async () => [] });
        }
        if (url.includes("/inventory")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => [
              {
                part_id: "FAN-MOD-R750",
                part_name: "Chassis Cooling Fan",
                part_description: "Low stock unit",
                hardware_compatibility: ["Dell PowerEdge R750"],
                warehouse_location: "HYD",
                available_quantity: 1,
                reserved_quantity: 0,
                minimum_stock_level: 2,
                is_low_stock: true,
                last_updated: new Date().toISOString(),
              },
            ],
          });
        }
        return Promise.resolve({ ok: true, status: 200, json: async () => [] });
      }),
    );

    seedAuthSession();
    window.history.pushState({}, "", "/inventory");
    render(<App />);

    expect(await screen.findByText(/Total Available Stock per Hub/i)).toBeInTheDocument();
    expect(screen.queryByText(/Inventory Actions Menu:/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Add \/ Import Stock/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Voice Entry Request/i })).not.toBeInTheDocument();
    expect(
      screen.getByText(/Baseline inventory includes seeded demonstration data/i),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Export CSV/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Voice Product Entry/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Ask AI Stock/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/Select spare part/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Select hardware model/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Select check hub/i)).toBeInTheDocument();
    expect(screen.getByText(/Compatible Permutations & Combinations/i)).toBeInTheDocument();
    const alertBanner = await screen.findByRole("alert");
    expect(alertBanner).toHaveTextContent(/Low Stock Warning:/i);
    expect(screen.getByText("Low Stock Warning")).toBeInTheDocument();
  });

  it("handles Knowledge Base PDF validation, clear, pending indexing, confirmation, category visibility, and input reset", async () => {
    let documents = [
      {
        document_id: "SOP-402",
        document_name: "SOP-402.pdf",
        title: "Existing SOP Manual",
        category: "sop",
        mime_type: "application/pdf",
        file_size_bytes: 2048,
        total_pages: 4,
        storage_uri: "local://SOP-402.pdf",
        is_demo_seeded: true,
        uploaded_by: "SYSTEM_SEED",
        created_at: new Date().toISOString(),
      },
    ];
    let resolveUpload!: (value: unknown) => void;

    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string) => {
        if (url.includes("/knowledge/documents/DOC-NEW1")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({
              document: documents[1],
              chunks: [
                {
                  chunk_id: "DOC-NEW1-P01",
                  document_id: "DOC-NEW1",
                  document_name: "rack-guide.pdf",
                  page_number: 1,
                  section_title: "1. Safety Overview",
                  content: "Indexed page content for Rack 6 diagnostics.",
                  relevance_score: 1.0,
                },
              ],
            }),
          });
        }
        if (url.includes("/knowledge/documents")) {
          return Promise.resolve({ ok: true, status: 200, json: async () => documents });
        }
        if (url.includes("/knowledge/upload")) {
          return new Promise((resolve) => {
            resolveUpload = resolve;
          });
        }
        return Promise.resolve({ ok: true, status: 200, json: async () => [] });
      }),
    );

    seedAuthSession();
    window.history.pushState({}, "", "/knowledge");
    render(<App />);

    expect(await screen.findByText("SOP-402")).toBeInTheDocument();
    // Filter to SOP so a newly uploaded technical_manual would normally be hidden unless reset
    fireEvent.click(screen.getByRole("button", { name: /^SOP \(1\)$/i }));

    const fileInput = screen.getByLabelText(/Choose PDF File/i) as HTMLInputElement;

    // 1. Invalid extension rejected on selection
    const badFile = new File(["hello"], "notes.txt", { type: "text/plain" });
    fireEvent.change(fileInput, { target: { files: [badFile] } });
    expect(
      await screen.findByText(/Only \.pdf enterprise documents are supported\./i),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Upload & Index PDF/i })).toBeDisabled();

    // 2. Empty 0-byte PDF rejected on selection
    const emptyPdf = new File([], "empty.pdf", { type: "application/pdf" });
    fireEvent.change(fileInput, { target: { files: [emptyPdf] } });
    expect(
      await screen.findByText(/Selected PDF file is empty \(0 bytes\)/i),
    ).toBeInTheDocument();

    // 3. Valid PDF selected -> filename & formatted size visible, previous error cleared
    const validPdf = new File([new Uint8Array(2048)], "rack-guide.pdf", {
      type: "application/pdf",
    });
    fireEvent.change(fileInput, { target: { files: [validPdf] } });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByText("rack-guide.pdf")).toBeInTheDocument();
    expect(screen.getByText("2.0 KB")).toBeInTheDocument();

    // 4. Clear resets selection and DOM input value
    fireEvent.click(screen.getByRole("button", { name: /Clear selected PDF/i }));
    expect(screen.queryByText("rack-guide.pdf")).not.toBeInTheDocument();
    expect(fileInput.value).toBe("");
    expect(screen.getByRole("button", { name: /Upload & Index PDF/i })).toBeDisabled();

    // 5. Re-select, enter title, submit -> pending indicator shown, then backend confirms indexing
    fireEvent.change(screen.getByPlaceholderText(/Document Title/i), {
      target: { value: "Rack 6 Field Guide" },
    });
    fireEvent.change(fileInput, { target: { files: [validPdf] } });
    fireEvent.click(screen.getByRole("button", { name: /Upload & Index PDF/i }));

    expect(
      await screen.findByText(/Uploading and indexing PDF — extracting pages for RAG search/i),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Uploading and indexing PDF\.\.\./i }),
    ).toBeDisabled();

    const uploadedDoc = {
      document_id: "DOC-NEW1",
      document_name: "rack-guide.pdf",
      title: "Rack 6 Field Guide",
      category: "technical_manual",
      mime_type: "application/pdf",
      file_size_bytes: 2048,
      total_pages: 7,
      storage_uri: "local://DOC-NEW1_rack-guide.pdf",
      is_demo_seeded: false,
      uploaded_by: "TECH-101",
      created_at: new Date().toISOString(),
    };
    documents = [...documents, uploadedDoc];

    await act(async () => {
      resolveUpload({
        ok: true,
        status: 201,
        json: async () => uploadedDoc,
      });
    });

    expect(
      await screen.findByText(/Successfully uploaded and indexed — Ready for RAG search/i),
    ).toBeInTheDocument();
    expect(screen.getByText("7 pages")).toBeInTheDocument();
    // Appears both in confirmation badge and in the Indexed Documents list
    expect(screen.getAllByText("DOC-NEW1").length).toBeGreaterThanOrEqual(2);
    expect(fileInput.value).toBe("");
    expect(await screen.findByText(/Indexed page content for Rack 6 diagnostics\./i)).toBeInTheDocument();
  });

  it("handles Inventory CSV/Excel/TSV validation, clear, import counts, partial-import errors, and failures", async () => {
    let importAttempt = 0;
    let resolveImport!: (value: unknown) => void;

    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string) => {
        if (url.includes("/inventory/import")) {
          importAttempt += 1;
          return new Promise((resolve) => {
            resolveImport = resolve;
          });
        }
        if (url.includes("/inventory/report")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({
              total_skus: 0,
              total_available_units: 0,
              total_reserved_units: 0,
              total_low_stock: 0,
              recent_movements_count: 0,
              warehouses: [],
            }),
          });
        }
        if (url.includes("/inventory/transactions")) {
          return Promise.resolve({ ok: true, status: 200, json: async () => [] });
        }
        if (url.includes("/inventory")) {
          return Promise.resolve({ ok: true, status: 200, json: async () => [] });
        }
        return Promise.resolve({ ok: true, status: 200, json: async () => [] });
      }),
    );

    useAuthStore.getState().setSession(
      "inv-jwt",
      {
        technician_id: "INV-201",
        name: "Meera Nair",
        email: "meera.inv@fieldpulse.ai",
        role: "inventory_manager",
        assigned_hub: "HYD",
        preferred_languages: ["English"],
        is_active: true,
        created_at: new Date().toISOString(),
      },
      new Date(Date.now() + 3600_000).toISOString(),
    );
    window.history.pushState({}, "", "/inventory");
    render(<App />);

    fireEvent.click(await screen.findByRole("button", { name: /Import CSV \/ Excel/i }));
    const fileInput = screen.getByLabelText(/Choose CSV, Excel, or TSV File/i) as HTMLInputElement;

    // 1. Invalid extension rejected
    const badFile = new File(["bad"], "manual.pdf", { type: "application/pdf" });
    fireEvent.change(fileInput, { target: { files: [badFile] } });
    expect(
      await screen.findByText(/Unsupported file format\. Please choose a \.csv, \.xlsx, or \.tsv file\./i),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Upload & Import Sheet/i })).toBeDisabled();

    // 2. Empty file rejected
    const emptyCsv = new File([], "empty.csv", { type: "text/csv" });
    fireEvent.change(fileInput, { target: { files: [emptyCsv] } });
    expect(
      await screen.findByText(/Selected file is empty \(0 bytes\)/i),
    ).toBeInTheDocument();

    // 3. Valid CSV selected & cleared
    const validCsv = new File(["part_id,available_quantity\nPSU-750W,5"], "stock.csv", {
      type: "text/csv",
    });
    fireEvent.change(fileInput, { target: { files: [validCsv] } });
    expect(screen.getByText("stock.csv")).toBeInTheDocument();
    expect(screen.getByText(`${validCsv.size} B`)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Clear selected spreadsheet/i }));
    expect(screen.queryByText("stock.csv")).not.toBeInTheDocument();
    expect(fileInput.value).toBe("");

    // 4. Clean import -> green confirmation with counts + reset input
    fireEvent.change(fileInput, { target: { files: [validCsv] } });
    fireEvent.click(screen.getByRole("button", { name: /Upload & Import Sheet/i }));
    expect(
      await screen.findByText(/Uploading and importing inventory records\.\.\./i),
    ).toBeInTheDocument();

    await act(async () => {
      resolveImport({
        ok: true,
        status: 200,
        json: async () => ({
          source: "spreadsheet:stock.csv",
          imported_count: 3,
          created_count: 1,
          updated_count: 2,
          errors: [],
          items: [],
        }),
      });
    });

    expect(
      await screen.findByText(/Inventory import complete \(spreadsheet:stock\.csv\)/i),
    ).toBeInTheDocument();
    expect(screen.getByText("3 imported")).toBeInTheDocument();
    expect(screen.getByText("1 created")).toBeInTheDocument();
    expect(screen.getByText("2 updated")).toBeInTheDocument();
    expect(fileInput.value).toBe("");

    // 5. Partial import -> amber warning + row errors shown
    fireEvent.change(fileInput, { target: { files: [validCsv] } });
    fireEvent.click(screen.getByRole("button", { name: /Upload & Import Sheet/i }));
    expect(
      await screen.findByText(/Uploading and importing inventory records\.\.\./i),
    ).toBeInTheDocument();
    await act(async () => {
      resolveImport({
        ok: true,
        status: 200,
        json: async () => ({
          source: "spreadsheet:stock.csv",
          imported_count: 2,
          created_count: 1,
          updated_count: 1,
          errors: ["Row 3: missing part_id / sku", "Row 5 (FAN-1): invalid numeric quantity"],
          items: [],
        }),
      });
    });

    expect(
      await screen.findByText(/Partial import complete \(spreadsheet:stock\.csv\) — 2 rows rejected/i),
    ).toBeInTheDocument();
    expect(screen.getByText("2 rejected")).toBeInTheDocument();
    expect(screen.getByText("Row 3: missing part_id / sku")).toBeInTheDocument();
    expect(screen.getByText("Row 5 (FAN-1): invalid numeric quantity")).toBeInTheDocument();

    // 6. Request-level failure -> rose alert inside import panel (not blue success banner)
    fireEvent.change(fileInput, { target: { files: [validCsv] } });
    fireEvent.click(screen.getByRole("button", { name: /Upload & Import Sheet/i }));
    expect(
      await screen.findByText(/Uploading and importing inventory records\.\.\./i),
    ).toBeInTheDocument();
    await act(async () => {
      resolveImport({
        ok: false,
        status: 422,
        statusText: "Unprocessable Entity",
        json: async () => ({ message: "Spreadsheet contains no data rows" }),
      });
    });

    expect(importAttempt).toBe(3);
    const importErrAlert = await screen.findByRole("alert");
    expect(importErrAlert).toHaveTextContent(/Spreadsheet contains no data rows/i);
    expect(importErrAlert.className).toContain("bg-rose-50");
  });

  it("enforces Admin-only Knowledge Base delete visibility, confirmation, refresh, and error handling", async () => {
    let docs = [
      {
        document_id: "TECHM-405",
        document_name: "rack-guide.pdf",
        title: "Rack 6 Custom Guide",
        category: "technical_manual",
        mime_type: "application/pdf",
        file_size_bytes: 2048,
        total_pages: 3,
        storage_uri: "local://TECHM-405_rack-guide.pdf",
        is_demo_seeded: false,
        uploaded_by: "TECH-101",
        created_at: new Date().toISOString(),
      },
    ];
    let deleteShouldFail = true;

    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string, init?: RequestInit) => {
        if (url.includes("/knowledge/documents/TECHM-405") && init?.method === "DELETE") {
          if (deleteShouldFail) {
            return Promise.resolve({
              ok: false,
              status: 500,
              statusText: "Internal Server Error",
              json: async () => ({ message: "Storage delete failed" }),
            });
          }
          docs = [];
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({
              status: "deleted",
              document_id: "TECHM-405",
              title: "Rack 6 Custom Guide",
              category: "technical_manual",
              storage_cleaned: true,
              audit_id: "AUD-DEL01",
              message: "Deleted Knowledge Base document 'Rack 6 Custom Guide' (TECHM-405).",
            }),
          });
        }
        if (url.includes("/knowledge/documents/TECHM-405")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({
              document: docs[0],
              chunks: [
                {
                  chunk_id: "TECHM-405-P01",
                  document_id: "TECHM-405",
                  document_name: "rack-guide.pdf",
                  page_number: 1,
                  section_title: "1. Overview",
                  content: "Custom guide page 1.",
                  relevance_score: 1.0,
                },
              ],
            }),
          });
        }
        if (url.includes("/knowledge/documents")) {
          return Promise.resolve({ ok: true, status: 200, json: async () => docs });
        }
        return Promise.resolve({ ok: true, status: 200, json: async () => [] });
      }),
    );

    // 1. Non-Admin (technician) does NOT see Delete button
    seedAuthSession();
    window.history.pushState({}, "", "/knowledge");
    const { unmount } = render(<App />);
    expect(await screen.findByText("TECHM-405")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Delete TECHM-405/i })).not.toBeInTheDocument();
    unmount();

    // 2. Admin sees Delete button, confirmation dialog with title & ID, and handles failure + success
    useAuthStore.getState().setSession(
      "admin-jwt",
      {
        technician_id: "TECH-103",
        name: "Arjun Verma",
        email: "admin@fieldpulse.ai",
        role: "admin",
        assigned_hub: "HYD",
        preferred_languages: ["English"],
        is_active: true,
        created_at: new Date().toISOString(),
      },
      new Date(Date.now() + 3600_000).toISOString(),
    );
    window.history.pushState({}, "", "/knowledge");
    render(<App />);

    const docBtn = await screen.findByText("TECHM-405");
    fireEvent.click(docBtn);
    expect(await screen.findByText("Custom guide page 1.")).toBeInTheDocument();

    const deleteBtn = screen.getByRole("button", { name: /Delete TECHM-405/i });
    fireEvent.click(deleteBtn);

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent(/Rack 6 Custom Guide/i);
    expect(dialog).toHaveTextContent(/ID: TECHM-405/i);

    // Failed delete shows error and does not falsely report success
    fireEvent.click(screen.getByRole("button", { name: /Confirm Delete/i }));
    expect(await screen.findByText(/Storage delete failed/i)).toBeInTheDocument();
    expect(screen.queryByText(/Deleted Knowledge Base document/i)).not.toBeInTheDocument();

    // Retry succeeds -> closes dialog, refreshes list, clears selected doc chunks, shows success
    deleteShouldFail = false;
    fireEvent.click(screen.getByRole("button", { name: /Confirm Delete/i }));

    expect(
      await screen.findByText(/Deleted Knowledge Base document 'Rack 6 Custom Guide' \(TECHM-405\)\./i),
    ).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByText("TECHM-405")).not.toBeInTheDocument();
    });
    expect(screen.queryByText("Custom guide page 1.")).not.toBeInTheDocument();
  });

  it("handles Dashboard API errors with Retry, empty states, corrected labels, and Pending Confirmations routing", async () => {
    seedAuthSession();
    let summaryFail = true;
    let activityFail = true;

    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string) => {
        if (url.includes("/dashboard/summary")) {
          if (summaryFail) {
            return Promise.resolve({
              ok: false,
              status: 500,
              statusText: "Internal Server Error",
              json: async () => ({ message: "Summary backend unavailable" }),
            });
          }
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({
              total_work_orders: 2,
              open_work_orders: 1,
              completed_work_orders: 1,
              pending_confirmations: 1,
              available_spare_parts: 15,
              low_stock_components: 0,
              active_voice_sessions: 0,
              avg_ai_response_latency_ms: 320,
              voice_session_status: "Standby",
              active_hubs_count: 1,
              total_units_consumed: 4,
              top_used_part: null,
              top_used_part_units: 0,
              top_consumed_products: [],
              demand_by_city: [],
              work_orders_by_status: [],
              inventory_by_part: [],
              escalated_work_orders_count: 1,
              critical_escalations_count: 1,
              escalations: [
                {
                  work_order_id: "WO-9852",
                  rack_id: "Rack 6",
                  warehouse: "HYD",
                  city: "Hyderabad",
                  technician_id: "TECH-101",
                  status: "in_progress",
                  age_hours: 12.5,
                  escalation_level: "critical",
                  escalation_message: "Admin Alert: stalled",
                  notify_admin: true,
                },
              ],
            }),
          });
        }
        if (url.includes("/dashboard/activity")) {
          if (activityFail) {
            return Promise.resolve({
              ok: false,
              status: 503,
              statusText: "Service Unavailable",
              json: async () => ({ message: "Activity feed unavailable" }),
            });
          }
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({
              recent_activities: [],
              recent_incidents: [],
              latency_series: [],
            }),
          });
        }
        if (url.includes("/actions")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => [
              {
                action_id: "ACT-INV-1",
                action_type: "stock_adjustment",
                status: "PENDING",
              },
            ],
          });
        }
        return Promise.resolve({ ok: true, status: 200, json: async () => [] });
      }),
    );

    render(<App />);

    // Executive subtitle + corrected labels
    expect(
      await screen.findByText(
        /Voice-assisted infrastructure diagnostics, knowledge retrieval, and safety-gated maintenance operations\./i,
      ),
    ).toBeInTheDocument();
    expect(screen.getByText(/Most Used Spare Parts \(Maintenance Demand\)/i)).toBeInTheDocument();
    expect(
      screen.getByText(/Top Spare-Part Stock Levels \(Available vs\. Reserved\)/i),
    ).toBeInTheDocument();

    // Summary + Activity error banners appear with Retry buttons (not silent zeros)
    expect(
      await screen.findByText(/Unable to load live dashboard metrics/i, {}, { timeout: 4000 }),
    ).toBeInTheDocument();
    expect(
      await screen.findByText(
        /Unable to load recent technician activities and incident reports/i,
        {},
        { timeout: 4000 },
      ),
    ).toBeInTheDocument();

    // Retry summary -> recovers metrics while activity error remains independent
    summaryFail = false;
    const retryButtons = screen.getAllByRole("button", { name: /Retry/i });
    fireEvent.click(retryButtons[0]);

    expect(await screen.findByText(/4 total units requested/i)).toBeInTheDocument();
    expect(screen.queryByText(/Unable to load live dashboard metrics/i)).not.toBeInTheDocument();
    expect(
      screen.getByText(/Unable to load recent technician activities and incident reports/i),
    ).toBeInTheDocument();

    // Empty states for charts
    expect(
      screen.getByText(/No spare-part maintenance demand recorded yet\./i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/No spare-part stock records available yet\./i),
    ).toBeInTheDocument();

    // Retry activity -> shows empty states for activities and incidents
    activityFail = false;
    fireEvent.click(screen.getByRole("button", { name: /Retry/i }));
    expect(
      await screen.findByText(/No recent technician activities recorded yet\./i),
    ).toBeInTheDocument();
    expect(screen.getByText(/No incident reports indexed yet\./i)).toBeInTheDocument();

    // Escalation card links to the work order's status filter
    const escLink = screen.getByRole("link", { name: /WO-9852/i });
    expect(escLink).toHaveAttribute("href", "/work-orders?status=in_progress");

    // Pending Confirmations routes to /inventory when only stock_adjustment is pending
    const pendingLink = await screen.findByRole("link", {
      name: /Pending Confirmations: 1 stock approval\(s\) in Inventory/i,
    });
    expect(pendingLink).toHaveAttribute("href", "/inventory");
  });

  it("handles Inventory error/retry, search/sort, history sources, stock adjustment confirmation, and banner tones", async () => {
    let failInventory = true;
    let resolveStockPatch!: (value: unknown) => void;
    let stockPatchCalls = 0;

    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string, init?: RequestInit) => {
        if (url.includes("/inventory/PSU-750W/stock") && init?.method === "PATCH") {
          stockPatchCalls += 1;
          return new Promise((resolve) => {
            resolveStockPatch = resolve;
          });
        }
        if (url.includes("/inventory/report")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({
              total_skus: 2,
              total_available_units: 7,
              total_reserved_units: 1,
              total_low_stock: 1,
              recent_movements_count: 2,
              warehouses: [],
            }),
          });
        }
        if (url.includes("/inventory/transactions")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => [
              {
                transaction_id: "TX-1",
                part_id: "PSU-750W",
                warehouse_location: "HYD",
                delta_available: 4,
                delta_reserved: 0,
                reason: "[CSV/EXCEL IMPORT] stock.csv",
                reference_id: "IMP-1",
                performed_by: "INV-201",
                created_at: "2026-12-05T10:00:00Z",
              },
              {
                transaction_id: "TX-2",
                part_id: "FAN-MOD-R750",
                warehouse_location: "BLR",
                delta_available: 2,
                delta_reserved: 0,
                reason: "[ERP SYNC: SAP_S4HANA] Batch ERP-1",
                reference_id: "ERP-1",
                performed_by: "INV-201",
                created_at: "2026-12-05T11:00:00Z",
              },
            ],
          });
        }
        if (url.includes("/inventory")) {
          if (failInventory) {
            return Promise.resolve({
              ok: false,
              status: 500,
              statusText: "Internal Server Error",
              json: async () => ({ message: "Inventory database unreachable" }),
            });
          }
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => [
              {
                part_id: "PSU-750W",
                part_name: "750W Platinum PSU",
                part_description: "Hot-plug server power supply",
                hardware_compatibility: ["Dell PowerEdge R750"],
                warehouse_location: "HYD",
                available_quantity: 6,
                reserved_quantity: 1,
                minimum_stock_level: 2,
                is_low_stock: false,
                last_updated: new Date().toISOString(),
              },
              {
                part_id: "FAN-MOD-R750",
                part_name: "Chassis Cooling Fan",
                part_description: "High-RPM thermal fan",
                hardware_compatibility: ["Dell PowerEdge R750"],
                warehouse_location: "BLR",
                available_quantity: 1,
                reserved_quantity: 0,
                minimum_stock_level: 2,
                is_low_stock: true,
                last_updated: new Date().toISOString(),
              },
            ],
          });
        }
        return Promise.resolve({ ok: true, status: 200, json: async () => [] });
      }),
    );

    useAuthStore.getState().setSession(
      "inv-jwt",
      {
        technician_id: "INV-201",
        name: "Meera Nair",
        email: "meera.inv@fieldpulse.ai",
        role: "inventory_manager",
        assigned_hub: "HYD",
        preferred_languages: ["English"],
        is_active: true,
        created_at: new Date().toISOString(),
      },
      new Date(Date.now() + 3600_000).toISOString(),
    );
    window.history.pushState({}, "", "/inventory");
    render(<App />);

    // 1. Error state with Retry button (waits for React Query retry: 1)
    expect(
      await screen.findByText(/Unable to load inventory: Inventory database unreachable/i, {}, { timeout: 4000 }),
    ).toBeInTheDocument();

    failInventory = false;
    fireEvent.click(screen.getByRole("button", { name: /Retry/i }));

    expect(await screen.findByText("750W Platinum PSU")).toBeInTheDocument();
    expect(screen.getByText("Chassis Cooling Fan")).toBeInTheDocument();

    // 2. Movement history shows readable Source badges & timestamp
    expect(screen.getByText("Spreadsheet")).toBeInTheDocument();
    expect(screen.getByText("ERP Batch (Simulated)")).toBeInTheDocument();

    // 3. Search & empty state + Sort
    const searchInput = screen.getByLabelText(/Search inventory/i);
    fireEvent.change(searchInput, { target: { value: "nonexistent-sku" } });
    expect(
      screen.getByText(/No spare parts match your current search or filters\./i),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Clear Search & Filters/i }));
    expect(screen.getByText("750W Platinum PSU")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Sort inventory/i), {
      target: { value: "low_stock" },
    });

    // 4. +2 restock opens confirmation dialog and prevents duplicate PATCHes
    const plusTwoButtons = screen.getAllByRole("button", { name: /\+2/i });
    fireEvent.click(plusTwoButtons[1]); // PSU-750W (second row when sorted low_stock first)
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent(/Confirm Direct Stock Adjustment/i);
    expect(dialog).toHaveTextContent(/PSU-750W/i);
    expect(dialog).toHaveTextContent(/\+2/);

    const confirmBtn = screen.getByRole("button", { name: /Confirm Stock Update/i });
    fireEvent.click(confirmBtn);
    fireEvent.click(confirmBtn);
    await waitFor(() => expect(stockPatchCalls).toBe(1));

    // Failure -> red error banner
    await act(async () => {
      resolveStockPatch({
        ok: false,
        status: 500,
        statusText: "Internal Server Error",
        json: async () => ({ message: "Stock update rejected by server" }),
      });
    });
    const errText = await screen.findByText(/Stock update rejected by server/i);
    const errBanner = errText.closest('[role="alert"]');
    expect(errBanner).not.toBeNull();
    expect(errBanner!.className).toContain("bg-rose-50");

    // Retry +2 -> green success banner
    fireEvent.click(screen.getAllByRole("button", { name: /\+2/i })[1]);
    fireEvent.click(await screen.findByRole("button", { name: /Confirm Stock Update/i }));
    await waitFor(() => expect(stockPatchCalls).toBe(2));
    await act(async () => {
      resolveStockPatch({
        ok: true,
        status: 200,
        json: async () => ({
          part_id: "PSU-750W",
          part_name: "750W Platinum PSU",
          part_description: "Hot-plug server power supply",
          hardware_compatibility: ["Dell PowerEdge R750"],
          warehouse_location: "HYD",
          available_quantity: 8,
          reserved_quantity: 1,
          minimum_stock_level: 2,
          is_low_stock: false,
          last_updated: new Date().toISOString(),
        }),
      });
    });
    const okBanner = await screen.findByRole("status");
    expect(okBanner).toHaveTextContent(/Updated PSU-750W \(available: 8\)/i);
    expect(okBanner.className).toContain("bg-emerald-50");
  });
});
