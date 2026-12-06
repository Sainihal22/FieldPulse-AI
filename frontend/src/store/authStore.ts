import { create } from "zustand";
import { persist } from "zustand/middleware";
import {
  registerAuthTokenGetter,
  registerUnauthorizedHandler,
} from "@/services/apiClient";
import type { TechnicianProfile } from "@/types/api";

interface AuthState {
  token: string | null;
  technician: TechnicianProfile | null;
  expiresAt: string | null;
  setSession: (token: string, technician: TechnicianProfile, expiresAt: string) => void;
  clearSession: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      token: null,
      technician: null,
      expiresAt: null,
      setSession: (token, technician, expiresAt) =>
        set({ token, technician, expiresAt }),
      clearSession: () => set({ token: null, technician: null, expiresAt: null }),
    }),
    {
      name: "fieldpulse-auth-session",
    },
  ),
);

registerAuthTokenGetter(() => useAuthStore.getState().token);
registerUnauthorizedHandler(() => useAuthStore.getState().clearSession());
