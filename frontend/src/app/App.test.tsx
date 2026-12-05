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

  it("redirects unauthenticated users to LoginPage and handles API errors gracefully", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 401,
        statusText: "Unauthorized",
        json: async () => ({ message: "Invalid technician ID/email or password" }),
      }),
    );

    render(<App />);
    expect(screen.getByText(/Technician Sign In/i)).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText(/Enter password/i), {
      target: { value: "wrongpass" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Sign In$/i }));

    expect(
      await screen.findByText(/Invalid technician ID\/email or password/i),
    ).toBeInTheDocument();
  });

  it("supports Demo Login and renders Dashboard metrics", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string) => {
        if (url.includes("/auth/demo-login")) {
          return Promise.resolve({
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
      }),
    );

    render(<App />);
    fireEvent.click(screen.getByText(/Demo Technician \(TECH-101/i));

    await waitFor(() => {
      expect(screen.getByText(/Operations Dashboard/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Demo Technician/i)).toBeInTheDocument();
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
});
