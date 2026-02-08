# MCQ Server Usage Guide

This guide explains how to set up, run, and interact with the **MCQ Server**, an MCP server designed to process MCQ Excel files, deduplicate questions, and generate study materials.

## 🚀 Prerequisites
- **Python 3.14+**
- **uv** (Python package installer and runner)
  - Installed at: `C:\Users\Lap Heaven\.local\bin\uv.exe`

## 📂 Project Structure
- `server/main.py`: The core MCP server logic.
- `server/dedup.py`: Deduplication logic using TF-IDF and Cosine Similarity.
- `server/sample_mcqs.xlsx`: Sample data file.
- `server/pyproject.toml`: Dependency configuration.
- `server/output/`: Directory where generated markdown and metadata are saved.

## ⚙️ Configuration
The server is integrated into your environment via the `mcp_config.json` file.

**Location**: `C:\Users\Lap Heaven\.gemini\antigravity\mcp_config.json`

**Configuration Entry:**
```json
"mcq-server": {
  "command": "C:\\Users\\Lap Heaven\\.local\\bin\\uv.exe",
  "args": [
    "run",
    "--project",
    "C:\\Users\\Lap Heaven\\Desktop\\MCQs Maker\\server",
    "python",
    "main.py"
  ],
  "env": {}
}
```

## 🛠️ How to Run & Test

### 1. Manual Test Run
To verify the server logic without using MCP, run the following command in your terminal:
```powershell
cd "C:\Users\Lap Heaven\Desktop\MCQs Maker\server"
& "C:\Users\Lap Heaven\.local\bin\uv.exe" run --project . python test_server.py
```

### 2. Using MCP Tools
The server exposes the following tools to the AI assistant:

| Tool | Purpose |
| :--- | :--- |
| `load_excel(path)` | Loads and deduplicates MCQs from an Excel file. |
| `get_topics()` | Returns a list of all loaded topic names. |
| `get_topic_mcqs(topic_name)` | Gets the token-safe JSON payload of questions for a specific topic. |
| `save_markdown(topic_name, markdown_text)` | Saves a generated study guide as a `.md` file in `topics/`. |
| `save_metadata(topic_name, metadata_json)` | Saves versioned metadata for a topic in `topics/`. |

## 📝 Example Workflow
1. **Load data**: Tell the assistant to "Load the sample MCQs excel file."
2. **List topics**: Ask "What topics are available?"
3. **Generate Guide**: Say "Create a study guide for the Percentages topic and save it."

## 🔧 Troubleshooting
- **JSON Syntax Errors**: Ensure `mcp_config.json` is perfectly formatted (no trailing commas or misplaced braces).
- **Dependency Issues**: If libraries are missing, run `uv sync` in the `server` directory.
- **Path Issues**: If moving the project, update the `--project` path in `mcp_config.json`.
