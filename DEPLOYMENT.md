# MCQ MCP Server Deployment Guide

This guide provides instructions for deploying the MCQ MCP server on **Azure VM** or **AWS EC2** (Free Tier compatible).

## 1️⃣ Cloud VM Setup

### Azure (Virtual Machine)
1. **Create a VM**: Search for 'Virtual Machines' → 'Create' → 'Azure Virtual Machine'.
2. **Image**: Ubuntu 22.04 LTS or Windows Server 2022.
3. **Size**: `Standard_B1s` (Free tier eligible).
4. **Networking**: Ensure Port **8000** (or your chosen port) is open in the **Network Security Group (NSG)**.

### AWS (EC2)
1. **Launch Instance**: Search for 'EC2' → 'Launch Instance'.
2. **Image**: Amazon Linux 2 or Ubuntu 22.04 LTS.
3. **Instance Type**: `t2.micro` (Free tier eligible).
4. **Security Group**: Add an **Inbound Rule** for Custom TCP on Port **8000**.

### Render.com (Easiest)
1. **Connect GitHub**: Connect your repository to Render.
2. **New Web Service**: Select your repo.
3. **Blueprint**: Render will automatically detect the `render.yaml` file and configure everything.
4. **Free Tier**: Use the standard free tier (512MB RAM).

---

## 2️⃣ Environment Setup

### Install Python & 
On Linux (Ubuntu):
```bash
sudo apt update
sudo apt install python3-pip python3-venv -y
```

### Clone & Install Dependencies
```bash
git clone <your-repo-url>
cd mcqs-maker
python3 -m venv .venv
source .venv/bin/activate
pip install sentence-transformers tiktoken pandas openpyxl scikit-learn mcp starlette uvicorn
```

---

## 3️⃣ Running the Server

### Option A: Standard MCP (stdio)
Recommended for local use or when used as a command in `mcp_config.json`.
```bash
python server.py --transport stdio
```

### Option B: HTTP/SSE (Cloud Hosting)
To expose the server to ChatGPT or other remote clients:
```bash
# Run with uvicorn for production-ready HTTP
python server.py --transport streamable-http --host 0.0.0.0 --port 8000
```

### Running in Background (Linux)
Use `nohup` or `screen` to keep the server running after you disconnect:
```bash
nohup python server.py --transport streamable-http --host 0.0.0.0 --port 8000 > server.log 2>&1 &
```

---

## 4️⃣ Connecting to ChatGPT
1. Go to **ChatGPT Settings** → **Connectors/Apps**.
2. **Add MCP Server**.
3. Use the **Public IP** of your VM: `http://<YOUR_VM_IP>:8000/mcp`.

---

## 5️⃣ Advanced: Domain & SSL (Optional)
For a professional setup, use a tool like **Cloudflare Tunnel** or **ngrok** to provide a secure HTTPS URL without opening ports manually.
```bash
cloudflared tunnel --url http://localhost:8000
```
This will give you a `*.trycloudflare.com` URL that you can use in ChatGPT.
