# M&A Legal Template-Fill MVP

Internal Python app for M&A legal teams with:

- a FastAPI backend service for auth, layout inspection, matter workflows, extraction, draft generation, and downloads
- a `React + Vite + TypeScript` frontend served by FastAPI in production
- the older Streamlit frontend retained in the repo as a temporary fallback during migration
- layout-driven DOCX templates under `layout/`
- one generated JSON schema per template, created only when missing
- encrypted local blob storage and SQLite metadata persistence

## Stack

- FastAPI
- React
- Vite
- TypeScript
- Tailwind CSS
- TanStack Query
- Streamlit
- SQLite
- encrypted local blob storage under `.pyapp/`
- `python-docx` for placeholder extraction
- OpenAI structured-output calls when `OPENAI_API_KEY` is configured
- Azure OpenAI structured-output calls through API key or Entra tenant + client certificate
- deterministic fallback extraction when no LLM credentials are configured

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env.local
cd frontend && npm install && cd ..
uvicorn main:app --reload
```

In a second shell:

```bash
source .venv/bin/activate
npm --prefix frontend run dev
```

For a production-style build served by FastAPI:

```bash
source .venv/bin/activate
npm --prefix frontend run build
uvicorn main:app --reload
```

- FastAPI backend: [http://127.0.0.1:8000](http://127.0.0.1:8000)
- Vite frontend dev server: usually [http://127.0.0.1:5173](http://127.0.0.1:5173)
- FastAPI serves the built SPA from `frontend/dist` in production mode
- Streamlit frontend remains available as a fallback: usually [http://127.0.0.1:8501](http://127.0.0.1:8501)

## Layout Folder

- Put legal `.docx` templates in [`layout/`](/Users/yannishadjoudj/Desktop/template_filling/layout).
- On backend startup, the app checks every `.docx` in `layout/`.
- If a sibling `.json` already exists, it is reused as-is and is never regenerated.
- If the `.json` is missing, placeholders are extracted with `python-docx`, metadata is enriched by the LLM when available, and the JSON is written once.
- If an existing `.json` is invalid, the app reports it as `invalid_json` in the admin layout view and does not overwrite it.

Each template JSON carries placeholder metadata such as:

- `description`
- `input_mode` (`fill` or `choose`)
- `kind`
- `options`
- runtime keys `value`, `found`, and `confidence`

## LLM Providers

The app now supports two LLM backends for schema enrichment and extraction:

- `openai`
  - configure `OPENAI_API_KEY`
- `azure_openai`
  - configure `AZURE_OPENAI_ENDPOINT` and `AZURE_OPENAI_DEPLOYMENT`
  - then either:
    - set `AZURE_OPENAI_API_KEY`, or
    - set `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, and a client certificate through `AZURE_CLIENT_CERTIFICATE_PATH` or `AZURE_CLIENT_CERTIFICATE_PEM`

Set `MA_LEGAL_LLM_PROVIDER=azure_openai` to force the Azure path explicitly.

## User Flows

- `lawyer`
  - sign in through the React workspace
  - create a matter from a valid layout template
  - review left-rail matter history
  - run extraction, edit/confirm fields, generate follow-up drafts, and generate preview/final DOCX drafts
- `admin`
  - sign in through the React workspace
  - inspect the layout registry
  - review schema health, placeholder previews, and download DOCX/JSON artifacts

The React SPA is now the primary frontend. The old Streamlit and Jinja pages remain in the repo for migration safety.

## API Surface

The backend now exposes JSON routes under `/api` for:

- session login/logout/current user
- session seeded-user listing
- layout template listing and detail
- matter listing and detail
- matter history
- extraction runs
- field updates
- preview/final draft generation
- internal follow-up draft generation

## Environment Variables

- `MA_LEGAL_DATA_DIR`: optional path for the SQLite database and encrypted blobs
- `MA_LEGAL_LAYOUT_DIR`: optional path to the folder containing `.docx` templates and generated `.json` schemas
- `MA_LEGAL_API_BASE_URL`: backend base URL used by the Streamlit client
- `MA_LEGAL_FRONTEND_DIST_DIR`: optional path to the built SPA assets served by FastAPI
- `MA_LEGAL_LLM_PROVIDER`: `openai`, `azure_openai`, or omitted for auto-detect
- `APP_ENCRYPTION_KEY`: key source for encrypted blob storage
- `OPENAI_API_KEY`: enables LLM-backed schema enrichment and extraction
- `OPENAI_MODEL`: optional model override
- `AZURE_OPENAI_ENDPOINT`: Azure OpenAI resource endpoint
- `AZURE_OPENAI_DEPLOYMENT`: Azure OpenAI deployment name
- `AZURE_OPENAI_API_VERSION`: Azure OpenAI API version
- `AZURE_OPENAI_API_KEY`: optional Azure OpenAI API key
- `AZURE_TENANT_ID`: Entra tenant used for certificate-based token acquisition
- `AZURE_CLIENT_ID`: Entra application client id
- `AZURE_CLIENT_CERTIFICATE_PATH`: path to a PEM, PFX, or P12 certificate bundle with private key
- `AZURE_CLIENT_CERTIFICATE_PEM`: inline PEM alternative to the certificate path
- `AZURE_CLIENT_CERTIFICATE_PASSWORD`: optional password for encrypted PEM/PFX material
- `AZURE_COGNITIVE_SCOPE`: defaults to `https://cognitiveservices.azure.com/.default`

## Verification

```bash
python3 -m py_compile main.py streamlit_app.py ma_legal/*.py pytests/*.py
python3 -m unittest discover -s pytests -v
npm --prefix frontend test
npm --prefix frontend run build
```
