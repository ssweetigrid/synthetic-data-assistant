# Data Assistant

AI-powered app for generating realistic synthetic datasets and querying data in natural language.

![Python](https://img.shields.io/badge/Python-3.12-blue)
![Streamlit](https://img.shields.io/badge/UI-Streamlit-ff4b4b)
![PostgreSQL](https://img.shields.io/badge/Database-PostgreSQL%2016-336791)
![Docker](https://img.shields.io/badge/Container-Docker%20Compose-2496ed)
![Gemini](https://img.shields.io/badge/LLM-Gemini%202.0%20Flash-4285F4)

---

## Overview

`Data Assistant` helps you:

- Generate realistic, schema-aware synthetic data from DDL or text instructions
- Store generated data directly in PostgreSQL
- Chat with your data using natural language (NL to SQL)
- See answers as tables and charts in a Streamlit interface

This project is ideal for demos, rapid prototyping, testing pipelines, and learning analytics workflows without using production data.

---

## Key Features

### 1) Synthetic Data Generation

- Upload schema files (`.sql`, `.ddl`, `.txt`) or describe structure in plain text
- Configure generation controls like **rows per table** and **temperature**
- Constraint-aware generation (primary keys, foreign keys, not-null columns, data types)
- Preview generated tables and row counts before exporting
- Natural language quick edits for iterative data refinement
- Export as individual CSV files or a ZIP bundle

### 2) Talk to Your Data

- Multi-turn conversational interface with streaming responses
- LLM function-calling to decide when SQL should run
- Transparent SQL execution shown in expandable panels
- Results displayed as dataframes and visual charts
- Built-in starter prompts for faster exploration

---

## Tech Stack

| Area | Technology |
|------|------------|
| Language | Python 3.12 |
| UI | Streamlit |
| LLM | Gemini 2.0 Flash (Google GenAI SDK + Vertex AI) |
| Database | PostgreSQL 16 |
| Observability | Langfuse (optional) |
| Containers | Docker + Docker Compose |

---

## Architecture at a Glance

1. User uploads schema or describes data requirements
2. Gemini generates structured synthetic records
3. Data is stored in PostgreSQL
4. User asks natural-language questions
5. Query engine uses tool/function-calling to execute SQL
6. Streamlit displays results as tables/charts with streaming feedback

---

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Google Cloud project with Vertex AI API enabled
- `gcloud` authenticated for Application Default Credentials:

```bash
gcloud auth application-default login
```

### 1. Configure environment

```bash
cp .env.example .env
```

Then update `.env`:

- Required: `GCP_PROJECT_ID`
- Optional: `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`

### 2. Add Google credentials (required for Vertex AI)

Create or download a service-account key with Vertex AI permissions and place it at:

`secrets/gcp-key.json`

The Docker app mounts `./secrets` to `/secrets` and uses:

`GOOGLE_APPLICATION_CREDENTIALS=/secrets/gcp-key.json`

### 3. Start the application

```bash
docker compose up --build -d
```

Open: [http://localhost:8501](http://localhost:8501)

### 4. Check service health

```bash
docker compose ps
docker compose logs -f app
```

### 5. Stop services

```bash
docker compose down
```

---

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `GCP_PROJECT_ID` | Yes | Google Cloud project ID |
| `GCP_LOCATION` | No | Vertex AI region (default: `us-central1`) |
| `GOOGLE_APPLICATION_CREDENTIALS` | Local runtime | Path to GCP service-account key |
| `POSTGRES_HOST` | No | PostgreSQL host (default: `db`) |
| `POSTGRES_PORT` | No | PostgreSQL port (default: `5432`) |
| `POSTGRES_DB` | No | Database name (default: `dataassistant`) |
| `POSTGRES_USER` | No | Database user (default: `postgres`) |
| `POSTGRES_PASSWORD` | No | Database password (default: `postgres`) |
| `LANGFUSE_PUBLIC_KEY` | No | Langfuse public key |
| `LANGFUSE_SECRET_KEY` | No | Langfuse secret key |
| `LANGFUSE_HOST` | No | Langfuse host (default: `cloud.langfuse.com`) |

---

## Project Structure

```text
data_assistant/
├── app/
│   ├── main.py                 # Streamlit entrypoint
│   ├── state.py                # Session state initialization
│   ├── gemini_client.py        # Gemini wrapper (streaming, JSON, tools, chat)
│   ├── observability.py        # Langfuse integration (no-op if not configured)
│   ├── database.py             # PostgreSQL layer (psycopg2)
│   ├── ddl_parser.py           # SQL/JSON DDL schema parsing
│   ├── data_generator.py       # Synthetic data generation engine
│   ├── query_engine.py         # NL to SQL + chat orchestration
│   └── ui/
│       ├── sidebar.py          # Navigation and status indicators
│       ├── data_generation.py  # Synthetic data UI
│       └── talk_to_data.py     # Chat with data UI
├── schemas/                    # Sample DDL files
│   ├── library_mgm.ddl
│   ├── restaurants.ddl
│   └── company_employee.ddl
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

---

## Gemini API Capabilities Used

| Capability | Purpose in this project |
|-----------|--------------------------|
| JSON response mode (`response_mime_type=application/json`) | Structured synthetic data generation |
| Streaming (`generate_content_stream`) | Live progress for generation and chat |
| Function/tool calling | Model decides when to execute SQL |
| Multi-turn chat (`contents`) | Context-aware conversation history |
| `system_instruction` | Stable behavior and instruction framing |

---

## Use Cases

- Build demo datasets quickly for presentations
- Prototype analytics dashboards with realistic fake data
- Test query logic and reporting workflows safely
- Teach SQL and data analysis with a conversational interface

---

## Development Notes

- Primary local workflow is Docker Compose.
- Keep credentials out of git (`.env`, service-account keys, secrets).
- If Langfuse keys are not set, observability gracefully degrades without breaking core functionality.
