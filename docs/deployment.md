# Deployment

## Local with a real AI model

Install Ollama on Windows and start its local service. Pull the model configured in `.env.example`:

```powershell
winget install --id Ollama.Ollama --exact
ollama pull qwen2.5:3b
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
python -m app.init_data
uvicorn app.main:app --reload
```

If Ollama is already installed, skip the `winget` command. Open `http://127.0.0.1:8000`. Demo accounts are `client` / `client-demo-password` and `agent` / `agent-demo-password`; these are for local coursework only. Change passwords and `JWT_SECRET` before any shared deployment.

## Docker

The application container does not include an LLM. Run Ollama on the host and point the container at it using `AI_PROVIDER=ollama`, `AI_MODEL=qwen2.5:3b`, and `AI_BASE_URL=http://host.docker.internal:11434/v1`.

Build and run with a persistent volume for the SQLite database and logs. The application creates its schema at startup but does not seed demo users in the container. Provision real accounts through a controlled process. Supply secrets through the platform's environment/secrets mechanism, never by baking `.env` into the image. The container runs as an unprivileged user.

```sh
docker build -t smart-support .
docker run --rm -p 8000:8000 -e JWT_SECRET='<generated-secret>' -e AI_PROVIDER=ollama -e AI_MODEL=qwen2.5:3b -e AI_BASE_URL=http://host.docker.internal:11434/v1 -v support-data:/service smart-support
```

For production set `APP_ENV=production`, `DATABASE_URL` to a supported durable SQLAlchemy database, `JWT_SECRET` to a random secret, and configure the external provider only where permitted. Use TLS and restrict network access to the service.
