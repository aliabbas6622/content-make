# MCQs Maker — MCP Server

An MCP (Model Context Protocol) server that reads Excel MCQs, deduplicates them
by topic using TF-IDF clustering, and exposes tools for ChatGPT / VS Code Copilot
to generate Markdown study guides.

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Run locally (stdio — for local MCP clients)

```bash
python server.py
```

### 3. Run with HTTPS tunnel (for ChatGPT / VS Code connectors)

**Easiest — use the start script (auto-restarts tunnel if it drops):**
```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```
It will print the MCP URL to paste into ChatGPT / VS Code.

**Manual — two terminals:**

Terminal 1 — Start the MCP server:
```bash
python server.py --transport streamable-http --host 0.0.0.0 --no-host-check
```

Terminal 2 — Start the Cloudflare tunnel:
```bash
cloudflared tunnel --url http://localhost:8000 --no-autoupdate
```

Copy the `https://....trycloudflare.com` URL from the tunnel output.

**In ChatGPT / VS Code — Add MCP connector:**
```
URL: https://<your-tunnel-subdomain>.trycloudflare.com/mcp
```

## Server Flags

| Flag | Default | Description |
|------|---------|-------------|
| `--transport` / `-t` | `stdio` | Transport: `stdio`, `sse`, or `streamable-http` |
| `--host` | `127.0.0.1` | Bind address (use `0.0.0.0` behind a tunnel) |
| `--port` | `8000` | Port to listen on |
| `--no-host-check` | off | Disable MCP SDK DNS-rebinding protection (required behind tunnels) |
| `--allow-origin` | — | Add a specific allowed host (repeatable) |

## HTTP Endpoints (streamable-http mode)

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/mcp` | POST | MCP JSON-RPC 2.0 (streamable-http transport) |
| `/health` | GET | Health check → `{"ok": true}` |
| `/.well-known/openapi.json` | GET | OpenAPI 3.1 schema for connector discovery |
| `/tools` | GET | Human-readable list of available MCP tools |

## MCP Tools

| Tool | Description |
|------|-------------|
| `load_mcq_excel` | Load/reload MCQs from an Excel file |
| `get_topics` | List all loaded topics with MCQ counts |
| `get_topic_mcqs` | Get deduplicated MCQs for a topic (JSON payload) |
| `save_markdown` | Save a generated Markdown study guide |
| `save_metadata` | Save topic metadata JSON |
| `get_system_prompt` | Get the prompt template for study guide generation |
| `list_saved_guides` | List all saved `.md` and `_meta.json` files |

## Excel Format

| Column | Required | Description |
|--------|----------|-------------|
| `Question` | ✅ | MCQ question text |
| `OptionA` – `OptionD` | ✅ | Four answer options |
| `Topic` | ✅ | Topic name (used for grouping) |
| `ReasoningHint` | ❌ | Optional hint for solution explanation |

## Troubleshooting

### "Unsafe URL" / "Error creating connector"
- The MCP client (ChatGPT/VS Code) requires **HTTPS**. Use a tunnel.
- Make sure you're using `/mcp` at the end of the URL, not just the bare domain.

### 421 Misdirected Request through tunnel
- The MCP SDK validates the `Host` header. Use `--no-host-check` when running
  behind any reverse proxy or tunnel.

### Cloudflare Tunnel returns HTML error pages / Error 1033
- Cloudflare quick tunnels are ephemeral — they can drop after idle time.
- Use `start.ps1` which auto-restarts the tunnel when it dies.
- Ensure the MCP server is running **before** starting the tunnel.
- Use `--no-autoupdate` with cloudflared to avoid mid-session restarts.
- Verify locally first: `curl http://localhost:8000/health`

### Tunnel URL changes on restart
- Cloudflare quick tunnels assign a random subdomain each time. You'll need to
  update the connector URL in ChatGPT/VS Code after restarting the tunnel.
- For a stable URL, use a named Cloudflare tunnel (requires a free CF account).

## Project Structure

```
MCQs Maker/
├── server.py           # MCP server (main entry point)
├── mcq_processor.py    # Excel loading, TF-IDF dedup, payload builder
├── start.ps1           # One-click launcher (server + tunnel + auto-restart)
├── sample_mcqs.xlsx    # Example MCQ dataset
├── requirements.txt    # Python dependencies
├── pyproject.toml      # Project metadata
└── topics/             # Generated study guides and metadata
```
"# content-make" 
