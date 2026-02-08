"""MCQ-to-Markdown MCP Server.

An MCP server that reads Excel MCQs, deduplicates them by topic,
and exposes tools for ChatGPT to generate Markdown study guides.

Usage:
    python server.py                              # stdio transport (default)
    python server.py --transport streamable-http   # HTTP transport for ChatGPT
    python server.py --transport sse               # legacy SSE transport

Connect to ChatGPT:
    In ChatGPT settings → Connectors/Apps → Add MCP server
    URL: http://localhost:8000/mcp  (streamable-http mode)
    Or Command: python server.py   (stdio mode)
"""

import os
import sys
import json
import re
import logging
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from mcq_processor import load_excel, deduplicate_mcqs, build_topic_payload

logging.basicConfig(level=logging.INFO, stream=sys.stderr)
logger = logging.getLogger(__name__)

# Resolve paths relative to this script's directory
BASE_DIR = Path(__file__).parent.resolve()
TOPICS_DIR = BASE_DIR / "topics"
TOPICS_DIR.mkdir(exist_ok=True)

mcp = FastMCP("mcqs-maker")


# ── Custom HTTP endpoints for connector discovery ──────────────────────
from starlette.requests import Request
from starlette.responses import JSONResponse


@mcp.custom_route("/health", methods=["GET"])
async def health_check(request: Request) -> JSONResponse:
    """Health-check endpoint for tunnel / connector probes."""
    return JSONResponse({"ok": True, "server": "mcqs-maker", "status": "running"})


@mcp.custom_route("/.well-known/openapi.json", methods=["GET"])
async def openapi_schema(request: Request) -> JSONResponse:
    """Minimal OpenAPI 3.1 schema so MCP clients can discover this server."""
    schema = {
        "openapi": "3.1.0",
        "info": {
            "title": "MCQs Maker MCP Server",
            "version": "1.0.0",
            "description": (
                "An MCP server that reads Excel MCQs, deduplicates them by "
                "topic, and exposes tools for generating Markdown study guides."
            ),
        },
        "servers": [{"url": str(request.base_url).rstrip("/")}],
        "paths": {
            "/mcp": {
                "post": {
                    "summary": "MCP Streamable-HTTP endpoint",
                    "description": "JSON-RPC 2.0 MCP endpoint (streamable-http transport)",
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {"type": "object"},
                            }
                        },
                    },
                    "responses": {
                        "200": {"description": "MCP JSON-RPC response"},
                    },
                }
            },
            "/health": {
                "get": {
                    "summary": "Health check",
                    "responses": {
                        "200": {"description": "Server is healthy"},
                    },
                }
            },
        },
    }
    return JSONResponse(schema)


@mcp.custom_route("/tools", methods=["GET"])
async def list_tools_http(request: Request) -> JSONResponse:
    """Human-readable tool listing (non-MCP convenience endpoint)."""
    tool_list = []
    tools = await mcp.list_tools()
    for t in tools:
        tool_info = {"name": t.name, "description": (t.description or "")[:200]}
        if t.inputSchema and "properties" in t.inputSchema:
            tool_info["parameters"] = list(t.inputSchema["properties"].keys())
        tool_list.append(tool_info)
    return JSONResponse({"tools": tool_list, "count": len(tool_list)})

# In-memory state
_mcq_data: dict[str, list[dict]] = {}
_versions: dict[str, int] = {}


def _sanitize_filename(name: str) -> str:
    """Convert a topic name to a safe filename."""
    return re.sub(r"[^\w\s-]", "", name).strip().replace(" ", "_").lower()


def _load_existing_versions():
    """Load version numbers from existing metadata files."""
    for meta_file in TOPICS_DIR.glob("*_meta.json"):
        try:
            data = json.loads(meta_file.read_text(encoding="utf-8"))
            topic = data.get("topic", "")
            version = data.get("version", 0)
            if topic:
                _versions[topic] = version
        except (json.JSONDecodeError, OSError):
            continue


_load_existing_versions()


# Default dataset path
DEFAULT_EXCEL_PATH = "sample_mcqs.xlsx"

def _do_load(file_path: str = "") -> str:
    """Internal loader — resolves path and populates _mcq_data."""
    global _mcq_data

    if not file_path:
        file_path = os.environ.get("MCQ_EXCEL_PATH", DEFAULT_EXCEL_PATH)

    path = Path(file_path)
    if not path.is_absolute():
        path = BASE_DIR / path

    try:
        _mcq_data = load_excel(str(path))
    except (FileNotFoundError, ValueError, PermissionError) as e:
        return f"Error: {e}"

    summary_lines = [f"Loaded {len(_mcq_data)} topics:"]
    for topic, mcqs in sorted(_mcq_data.items()):
        summary_lines.append(f"  - {topic}: {len(mcqs)} MCQs")

    return "\n".join(summary_lines)


# Pre-load the default dataset at startup
_do_load()


@mcp.tool()
def load_excel(path: str = "") -> str:
    """Load MCQs from an Excel file and group them by topic.

    Args:
        path: Path to the Excel file. If empty, uses 'sample_mcqs.xlsx'
              or the MCQ_EXCEL_PATH environment variable.

    Returns:
        Summary of loaded topics and MCQ counts.
    """
    return _do_load(path)


@mcp.tool()
def get_topics() -> list[str]:
    """List all loaded topic names.

    Returns:
        List of topic names.
    """
    if not _mcq_data:
        return []
    return sorted(_mcq_data.keys())


@mcp.tool()
def get_topic_mcqs(topic_name: str, max_mcqs: int = 25) -> str:
    """Get deduplicated MCQs for a topic as a JSON payload.

    ChatGPT should use this payload to generate a Markdown study guide.
    The payload includes representative MCQs (deduplicated via semantic
    similarity), limited to max_mcqs per topic and ~300 tokens.

    Args:
        topic_name: The topic name (must match a loaded topic).
        max_mcqs: Maximum number of MCQs to return (default 25, target 20-30).

    Returns:
        JSON payload with topic, mcq_examples, and version.
    """
    if not _mcq_data:
        return "No data loaded. Call load_excel first."

    if topic_name not in _mcq_data:
        available = ", ".join(sorted(_mcq_data.keys()))
        return f"Topic '{topic_name}' not found. Available topics: {available}"

    max_mcqs = max(10, min(30, max_mcqs))
    mcqs = _mcq_data[topic_name]
    deduped = deduplicate_mcqs(mcqs, max_count=max_mcqs)

    version = _versions.get(topic_name, 1)
    payload = build_topic_payload(topic_name, deduped, version=version)

    return json.dumps(payload, indent=2)


@mcp.tool()
def save_markdown(topic_name: str, markdown_text: str) -> str:
    """Save a Markdown study guide for a topic.

    ChatGPT should call this after generating Markdown from the MCQ payload.

    Args:
        topic_name: The topic name.
        markdown_text: The full Markdown content to save.

    Returns:
        Confirmation with the file path.
    """
    if not markdown_text.strip():
        return "Error: Content is empty."

    filename = _sanitize_filename(topic_name) + ".md"
    filepath = TOPICS_DIR / filename

    try:
        filepath.write_text(markdown_text, encoding="utf-8")
    except OSError as e:
        return f"Error saving file: {e}"

    return f"Saved Markdown study guide to: {filepath}"


@mcp.tool()
def save_metadata(topic_name: str, metadata_json: str) -> str:
    """Save metadata JSON for a topic.

    The metadata should include: topic, mcq_count, version, patterns,
    and core_ideas. ChatGPT generates this after creating the study guide.

    Args:
        topic_name: The topic name.
        metadata_json: JSON string with metadata fields.

    Returns:
        Confirmation with the file path.
    """
    try:
        meta = json.loads(metadata_json)
    except json.JSONDecodeError as e:
        return f"Error: Invalid JSON — {e}"

    # Ensure required fields
    meta.setdefault("topic", topic_name)
    meta.setdefault("version", _versions.get(topic_name, 0) + 1)

    # Update version tracker
    _versions[topic_name] = meta["version"]

    filename = _sanitize_filename(topic_name) + "_meta.json"
    filepath = TOPICS_DIR / filename

    try:
        filepath.write_text(
            json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    except OSError as e:
        return f"Error saving file: {e}"

    return f"Saved metadata to: {filepath}"

@mcp.tool()
def get_system_prompt() -> str:
    """Get the system prompt instructions for ChatGPT.

    Use this to understand how to format the study guide from the MCQ payload.
    """
    return """
You are an expert educator. Your task is to generate a comprehensive, premium Markdown study guide from a JSON payload of MCQs.

### Structure Rules:
1. **Title**: H1 with the Topic Name.
2. **Core Concepts**: Bullet points explaining key ideas, formulas, and concepts found in the MCQs.
3. **Formulas**: Use fenced code blocks for important mathematical or scientific formulas.
4. **Common Pitfalls**: A section titled 'Trap & Tips' highlighting common mistakes or tricky patterns.
5. **Solved Examples**: For each MCQ in the payload:
   - Present the Question.
   - List the Options clearly.
   - Provide a Detailed Reasoning / Step-by-step solution.
   - If a `reasoning_hint` is provided, incorporate it into the solution logic.
6. **Tone**: Educational, encouraging, and highly structured.

Do not include any pre-amble or post-amble. Only output the Markdown content.
""".strip()


@mcp.tool()
def list_saved_guides() -> str:
    """List all previously saved study guides and metadata files.

    Returns:
        JSON array of saved files with their sizes and last modified times.
    """
    files = []
    for f in TOPICS_DIR.iterdir():
        if f.is_file():
            stats = f.stat()
            files.append({
                "name": f.name,
                "size_kb": round(stats.st_size / 1024, 2),
                "modified": stats.st_mtime
            })
    
    if not files:
        return "No guides saved yet."
        
    return json.dumps(files, indent=2)


def main():
    """Run the MCP server."""
    import argparse

    parser = argparse.ArgumentParser(description="MCQ Maker MCP Server")
    parser.add_argument(
        "--transport", "-t",
        choices=["stdio", "sse", "streamable-http"],
        default="stdio",
        help="Transport protocol (default: stdio)",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host to bind to (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port to bind to (default: 8000)",
    )
    parser.add_argument(
        "--allow-origin",
        action="append",
        default=[],
        help="Additional allowed origins for tunneled access (e.g. 'my-tunnel.trycloudflare.com')",
    )
    parser.add_argument(
        "--no-host-check",
        action="store_true",
        help="Disable DNS rebinding protection (use when behind a tunnel/proxy)",
    )

    # Support legacy positional arg: `python server.py sse`
    args, unknown = parser.parse_known_args()
    if unknown and unknown[0].lower() in ("sse", "streamable-http"):
        args.transport = unknown[0].lower()

    if args.transport in ("sse", "streamable-http"):
        mcp.settings.host = args.host
        mcp.settings.port = args.port

        # Allow tunnel domains through host/origin validation
        if args.no_host_check:
            mcp.settings.transport_security.enable_dns_rebinding_protection = False
            logger.info("DNS rebinding protection disabled (tunnel mode)")
        elif args.allow_origin:
            for origin in args.allow_origin:
                mcp.settings.transport_security.allowed_hosts.append(origin)
                mcp.settings.transport_security.allowed_origins.append(
                    f"https://{origin}"
                )

        logger.info(
            "Starting MCQ Maker in %s mode on http://%s:%d",
            args.transport, args.host, args.port,
        )

    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
