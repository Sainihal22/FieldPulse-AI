import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { useAuthStore } from "@/store/authStore";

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
});
