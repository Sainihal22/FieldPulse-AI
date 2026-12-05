import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "@/layouts/AppLayout";
import { AuditTelemetryPage } from "@/pages/AuditTelemetryPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { InventoryPage } from "@/pages/InventoryPage";
import { KnowledgeBasePage } from "@/pages/KnowledgeBasePage";
import { LiveVoicePage } from "@/pages/LiveVoicePage";
import { LoginPage } from "@/pages/LoginPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { WorkOrdersPage } from "@/pages/WorkOrdersPage";
import { useAuthStore } from "@/store/authStore";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const token = useAuthStore((s) => s.token);
  const expiresAt = useAuthStore((s) => s.expiresAt);
  const isExpired =
    Boolean(expiresAt) && Number.isFinite(Date.parse(expiresAt!)) && Date.parse(expiresAt!) <= Date.now();
  if (!token || isExpired) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <AppLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<DashboardPage />} />
            <Route path="voice" element={<LiveVoicePage />} />
            <Route path="knowledge" element={<KnowledgeBasePage />} />
            <Route path="inventory" element={<InventoryPage />} />
            <Route path="work-orders" element={<WorkOrdersPage />} />
            <Route path="audit" element={<AuditTelemetryPage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
