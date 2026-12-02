# FieldPulse AI – Setup & Cloud Deployment Guide

## Prerequisites
- Python 3.12+ (tested on Python 3.15)
- Node.js 20+ and npm 10+
- For live audio conversations: A `GEMINI_API_KEY` from Google AI Studio
- For Stage 2 Cloud Deployment: Google Cloud Project with Firestore, Cloud Storage, Vertex AI Search, and Cloud Run APIs enabled

---

## Stage 1 – Local Hackathon Prototype

### 1. Backend
```powershell
cd backend
copy .env.example .env
# Set GEMINI_API_KEY=<your-api-key> in backend/.env for real-time Gemini Live voice
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
- Swagger UI: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/health`

### 2. Frontend
```powershell
cd frontend
copy .env.example .env
npm install
npm run dev
```
- Console URL: `http://localhost:5173`
- Seeded Demo Login: Click **Demo Technician (TECH-101 · HYD)** or use `demo.tech@fieldpulse.ai` / `FieldPulse@2026`.

### 3. Running Automated Tests & Lint
```powershell
# Backend tests + Ruff lint
backend\.venv\Scripts\python.exe -m pytest backend\tests
backend\.venv\Scripts\python.exe -m ruff check backend\app backend\tests

# Frontend TypeScript check, Vite build, and Vitest suite
npm --prefix frontend run build
npm --prefix frontend test
```

---

## Stage 2 – Google Cloud Production Deployment (Firestore, GCS, Vertex AI Search, Cloud Run)

### 1. Enable Required APIs
```bash
gcloud services enable \
  run.googleapis.com \
  firestore.googleapis.com \
  storage.googleapis.com \
  discoveryengine.googleapis.com \
  secretmanager.googleapis.com
```

### 2. Create Cloud Resources
1. **Cloud Storage**: Create bucket (`gs://<your-sop-bucket>`) and upload SOP PDFs from `sample_data/sop_documents/`.
2. **Vertex AI Search**: Create an unstructured Data Store in Discovery Engine pointing to `gs://<your-sop-bucket>/*`.
3. **Cloud Firestore**: Create a Firestore Native mode database (`(default)`) and configure composite indexes for `audit_logs (session_id ASC, created_at DESC)` and `work_orders (status ASC, created_at DESC)`.
4. **Secret Manager**: Store `GEMINI_API_KEY` and `JWT_SECRET_KEY`.

### 3. Deploy Backend to Cloud Run (WebSocket Support Enabled)
```bash
gcloud run deploy fieldpulse-backend \
  --source . \
  --dockerfile backend/Dockerfile \
  --region asia-south1 \
  --session-affinity \
  --timeout 3600 \
  --set-env-vars "APP_ENV=production,DB_BACKEND=firestore,RAG_BACKEND=vertex_search,STORAGE_BACKEND=gcs,GCP_PROJECT_ID=<PROJECT_ID>,GCS_SOP_BUCKET=<BUCKET>,VERTEX_SEARCH_DATA_STORE_ID=<DATA_STORE_ID>,GEMINI_LIVE_MODEL=gemini-3.8-live" \
  --set-secrets "GEMINI_API_KEY=GEMINI_API_KEY:latest,JWT_SECRET_KEY=JWT_SECRET_KEY:latest"
```

### 4. Deploy Frontend to Cloud Run (or Firebase Hosting)
```bash
gcloud run deploy fieldpulse-frontend \
  --source . \
  --dockerfile frontend/Dockerfile \
  --region asia-south1 \
  --allow-unauthenticated
```
