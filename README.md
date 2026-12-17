# ShaadiSetu

Intelligent wedding seating & accessibility optimization workspace.

All runtimes (`Python 3.11`, `Node.js 22 LTS`), dependencies, caches, and local data are isolated strictly inside `/Users/anujsule/Desktop/WinterHacks/`. Deleting this directory removes every downloaded runtime, package, and cache without touching global system configuration.

---

## Git Workflow

- `main` is the stable branch.
- Create short-lived feature branches for new phases or changes (`git checkout -b feat/<name>`), then merge back to `main` once verified.

---

## 1. Setup Isolated Runtimes & Dependencies

Run from the workspace root (`/Users/anujsule/Desktop/WinterHacks`):

```bash
# Downloads Node.js 22 LTS + Python 3.11 into .tools/ and creates .venv/
bash scripts/setup_runtimes.sh

# Activate the workspace-isolated toolchain and caches (bash or zsh)
source scripts/env.sh

# Install backend dependencies into .venv/
pip install -r backend/requirements.txt

# Install frontend dependencies into frontend/node_modules/
npm --prefix frontend install
```

Verify isolated runtimes:

```bash
python --version   # Python 3.11.x (.venv)
node --version     # v22.x.x (.tools/node)
npm --version
```

---

## 2. Running Tests & Builds

Always source `scripts/env.sh` first in your shell:

```bash
source scripts/env.sh
```

### Backend Tests

```bash
pytest backend/tests --rootdir=backend -c backend/pyproject.toml
```

Or from inside `backend/`:

```bash
cd backend && pytest
```

### Frontend Tests & Production Build

```bash
npm --prefix frontend test
npm --prefix frontend run build
```

---

## 3. Running Both Applications Locally

Open two terminals in `/Users/anujsule/Desktop/WinterHacks`, and run `source scripts/env.sh` in each.

**Terminal 1 — FastAPI Backend (`http://127.0.0.1:8000`):**

```bash
source scripts/env.sh
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

**Terminal 2 — React + Vite Frontend (`http://127.0.0.1:5173`):**

```bash
source scripts/env.sh
npm --prefix frontend run dev
```

Vite proxies `/api/*` requests to `http://127.0.0.1:8000`, so opening `http://127.0.0.1:5173` queries `GET /api/v1/health` and displays the live backend status.
