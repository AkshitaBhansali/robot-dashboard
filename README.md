# Interaction Analytics Dashboard — Robot Logging Pipeline

A full-stack pipeline that captures robot interaction events (voice commands, gestures, wake-word triggers), stores them in MongoDB, exposes usage and quality metrics through a REST API, flags anomalous sessions with machine learning, and visualises everything in a live React dashboard.

![Dashboard](docs/dashboard.png)

## Project Structure

```text
robot-dashboard/
├── schema/
├── backend/
│   ├── config/
│   ├── middleware/
│   ├── models/
│   └── routes/
├── simulator/
├── ml/
│   ├── train.py
│   ├── requirements.txt
│   ├── labels.csv
│   └── results.txt
├── frontend/
│   └── src/
└── docs/
```

- **schema/**: JSON Schema contracts for events, sessions, and API responses
- **backend/**: Express.js + MongoDB API
- **simulator/**: Python script that generates simulated robot events, including labelled anomalous sessions
- **ml/**: Session-level anomaly detection (feature extraction, training, scoring)
- **frontend/**: React dashboard (Vite + Recharts)
- **docs/**: Screenshots

## Prerequisites

- Node.js 18+
- Python 3.9+
- MongoDB Atlas account (Free Tier supported)

## Setup

### 1. Backend

```bash
cd backend
npm install
cp .env.example .env
```

Edit the `.env` file and add your MongoDB connection string and port:

```text
MONGO_URI=mongodb+srv://<user>:<password>@<cluster-host>.mongodb.net/?retryWrites=true&w=majority
PORT=3000
```

In MongoDB Atlas, make sure a database user exists and your IP address is allowed under Network Access.

If your connection string does not name a database, Mongoose uses the default database called `test`. The ML script reads the same database (see below).

### 2. Simulator

```bash
cd simulator
pip install requests
```

### 3. Frontend

```bash
cd frontend
npm install
cp .env.example .env    # optional, defaults to http://localhost:3000
```

### 4. Machine learning (optional, for the anomaly panel)

```bash
cd ml
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

`train.py` reads `MONGO_URI` from `backend/.env`. It uses the `test` database by default; set `MONGO_DB` in the environment if your data lives in a different database.

## Running the Project

Open three terminals.

### Terminal 1 — Backend

```bash
cd backend
npm start
```

Expected output:

```text
MongoDB connected!
Server running on http://localhost:3000
```

### Terminal 2 — Simulator

```bash
cd simulator
python simulator.py
```

Press Ctrl+C to stop the simulator.

Optional flags:

- `--fast` shortens all waits about 20 times, for generating data quickly
- `--sessions N` stops after N sessions

For example, `python simulator.py --fast --sessions 500` generates a training set in a few minutes.

About 8% of sessions are generated as anomalies (slow processing, low confidence with noise and retries, or a burst of failures). The ground truth for every session is appended to `ml/labels.csv`. It is used only to evaluate the models and is never sent to the API or used as a feature.

### Terminal 3 — Frontend

```bash
cd frontend
npm run dev
```

Open http://localhost:5173.

### Scoring sessions (run after generating data)

```bash
cd ml
source venv/bin/activate
python train.py
```

This prints the evaluation metrics, saves them to `ml/results.txt`, and writes an anomaly score for every completed session to the `session_scores` collection. Scores are a snapshot: they update only when `train.py` is run again.

## Dashboard

The dashboard polls `GET /api/metrics` and `GET /api/quality` every 5 seconds and renders:

- Four KPI tiles: total events, success rate, processing latency, active sessions
- Processing latency over time (per minute, last 60 minutes)
- Success rate and confidence over time (per minute, last 60 minutes)
- Quality donut: great / lucky / broken / bad
- Confidence distribution across score ranges
- Anomalous sessions: the 10 most anomalous flagged sessions, from `GET /api/anomalies` (polled every 30 seconds, since scores change only when `train.py` runs)

The frontend talks to the backend only through `frontend/src/api.js`, using the response contracts in `schema/`, so it stays decoupled from the backend internals. If the backend becomes unreachable, the dashboard shows a banner and keeps the last data it received. Chart times are in UTC.

## Anomaly Detection

Session-level anomaly detection runs offline in `ml/train.py`.

- **Features** (one vector per completed session): event count, average confidence, success rate, retries per event, low-confidence fraction, average processing latency, average response latency, and voice and gesture event counts.
- **Models:** Isolation Forest (unsupervised), and AdaBoost and XGBoost (supervised, evaluated with 5-fold stratified cross-validation so every prediction is out-of-fold).
- **Labels:** the simulator's ground truth in `ml/labels.csv`, used only for evaluation.
- **Output:** the Isolation Forest scores every completed session into the `session_scores` collection, and `GET /api/anomalies` serves the top flagged sessions to the dashboard.

Results on 503 labelled sessions (52 simulated anomalies):

| Model            | Precision | Recall | F1   | PR-AUC |
| ---------------- | --------- | ------ | ---- | ------ |
| Isolation Forest | 0.78      | 0.75   | 0.76 | 0.84   |
| AdaBoost         | 0.94      | 0.96   | 0.95 | 0.95   |
| XGBoost          | 0.91      | 0.94   | 0.92 | 0.96   |

Notes and limitations:

- The anomalies are injected by the same simulator that generates the data, so these numbers show that the pipeline works, not how it would perform on real robot logs.
- With only 52 anomalies, AdaBoost and XGBoost are not meaningfully different.
- The Isolation Forest uses `contamination=0.08`, so it flags about 8% of sessions by construction.
- Unsupervised detection is the realistic option for real data, where labelled anomalies would be scarce.

## API Endpoints

| Method | Endpoint                        | Description                                                            |
| ------ | ------------------------------- | ---------------------------------------------------------------------- |
| POST   | `/api/sessions/start`           | Start a new session                                                    |
| POST   | `/api/sessions/end/:session_id` | End a session and compute summaries                                    |
| GET    | `/api/sessions`                 | Retrieve all sessions                                                  |
| GET    | `/api/sessions/:id/events`      | Retrieve all events for a session                                      |
| POST   | `/api/events`                   | Create a new event (validated against `schema/event.schema.json`)      |
| GET    | `/api/events`                   | Retrieve or filter events                                              |
| GET    | `/api/metrics`                  | Retrieve usage metrics                                                 |
| GET    | `/api/quality`                  | Retrieve quality metrics                                               |
| GET    | `/api/anomalies`                | Retrieve flagged sessions and anomaly counts from the last scoring run |

## Schema and Contracts

All event, session, and API response structures are defined in the `schema/` directory as JSON Schema Draft-07 documents.

The `POST /api/events` endpoint validates incoming payloads against `schema/event.schema.json` using **AJV** before storing them in MongoDB.

Per the schema, `processing_latency_ms` and `response_latency_ms` are `null` for `wake_word` events, and the simulator and metrics queries follow this.

## Technology Stack

- **Backend:** Node.js, Express.js, Mongoose
- **Database:** MongoDB Atlas
- **Validation:** AJV (JSON Schema Validation)
- **Simulator:** Python
- **Machine learning:** Python, pandas, scikit-learn (Isolation Forest, AdaBoost), XGBoost, PyMongo
- **Frontend:** React, Vite, Recharts

## Features

- Robot session lifecycle management
- Event ingestion and validation
- Usage analytics and metrics
- Quality monitoring endpoints
- JSON Schema–based API contracts
- Simulated robot event generation for testing, including labelled anomalous sessions
- Session-level anomaly detection with Isolation Forest, AdaBoost and XGBoost
- Live React dashboard with KPI tiles, trend charts, quality donut, confidence distribution and an anomalous sessions table