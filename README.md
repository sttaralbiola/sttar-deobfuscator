# Sttar Deobfuscator

Static Lua deobfuscator web app for **WeAreDevs Obfuscator v1.0.0** scripts, ready to deploy on Render.

## Features
- **Single & Bulk Upload**: Upload multiple `.lua` or `.txt` files at once, or paste code directly.
- **Numbered Outputs**: Successful scripts are named `deobfuscated_1.lua`, `deobfuscated_2.lua`, ... (or `.txt`), with individual download, copy, and bulk `.zip` download.
- **Browser Notifications**: Optional notification permission so you get alerted as soon as processing finishes.
- **UptimeRobot Ready**: Includes `GET` / `HEAD` `/health` endpoint returning `200 OK` JSON.
- **Safe Static Analysis**: Pure Python static parsing (no Lua code execution on the server).

## Deploy to Render
1. Push this folder to a GitHub repository.
2. Go to [Render](https://render.com) -> **New +** -> **Web Service** (or **Blueprint** using `render.yaml`).
3. If configuring manually:
   - **Runtime**: Python 3
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn app:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path**: `/health`
4. (Optional) Add your Render URL + `/health` (e.g., `https://sttar-deobfuscator.onrender.com/health`) to **UptimeRobot** with a 5-minute interval to keep the free instance warm.

## Run Locally
```bash
pip install -r requirements.txt
uvicorn app:app --reload --port 8000
```
Open `http://localhost:8000`.
