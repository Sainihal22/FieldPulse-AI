export interface HealthResponse {
  status: "healthy" | "degraded";
  service: string;
  environment: string;
  adapters: {
    database: string;
    rag: string;
    storage: string;
    gemini_configured: boolean;
    gemini_live_model: string;
  };
  timestamp: string;
}

export interface ApiErrorPayload {
  error_code: string;
  message: string;
  details?: Record<string, unknown>;
  request_id?: string;
}
