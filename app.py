import io
import time
import zipfile
from typing import List, Optional

from fastapi import FastAPI, File, Form, UploadFile, HTTPException
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from deobfuscator import deobfuscate_wearedevs

app = FastAPI(title="Sttar Deobfuscator", version="1.0.0")

MAX_FILE_BYTES = 1_500_000  # 1.5 MB per file (Render free tier friendly)
MAX_BATCH_FILES = 20

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def index():
    return FileResponse("static/index.html")


@app.api_route("/health", methods=["GET", "HEAD"])
async def health():
    return JSONResponse(
        status_code=200,
        content={
            "status": "ok",
            "service": "Sttar Deobfuscator",
            "timestamp": int(time.time()),
        },
    )


@app.post("/api/deobfuscate")
async def api_deobfuscate(
    files: Optional[List[UploadFile]] = File(default=None),
    raw_code: Optional[str] = Form(default=None),
    output_ext: str = Form(default="lua"),
):
    ext = "txt" if output_ext.strip().lower() == "txt" else "lua"
    inputs = []

    if files:
        if len(files) > MAX_BATCH_FILES:
            raise HTTPException(
                status_code=400,
                detail=f"Maximum of {MAX_BATCH_FILES} files allowed per batch.",
            )
        for f in files:
            raw = await f.read()
            if len(raw) > MAX_FILE_BYTES:
                inputs.append((f.filename or "untitled.lua", None, "File exceeds 1.5 MB limit."))
                continue
            try:
                text = raw.decode("utf-8", errors="replace")
            except Exception:
                inputs.append((f.filename or "untitled.lua", None, "Unable to decode file as UTF-8 text."))
                continue
            inputs.append((f.filename or "untitled.lua", text, None))

    if raw_code and raw_code.strip():
        if len(raw_code.encode("utf-8")) > MAX_FILE_BYTES:
            inputs.append(("pasted_script.lua", None, "Pasted script exceeds 1.5 MB limit."))
        else:
            inputs.append(("pasted_script.lua", raw_code, None))

    if not inputs:
        raise HTTPException(status_code=400, detail="No .lua/.txt files or code provided.")

    results = []
    success_counter = 0

    for idx, (orig_name, content, pre_err) in enumerate(inputs, start=1):
        if pre_err:
            results.append(
                {
                    "index": idx,
                    "original_name": orig_name,
                    "output_name": None,
                    "success": False,
                    "error": pre_err,
                    "code": None,
                    "stats": None,
                }
            )
            continue

        res = deobfuscate_wearedevs(content)
        if res.get("success"):
            success_counter += 1
            out_name = f"deobfuscated_{success_counter}.{ext}"
            results.append(
                {
                    "index": idx,
                    "original_name": orig_name,
                    "output_name": out_name,
                    "success": True,
                    "error": None,
                    "code": res["code"],
                    "stats": res["stats"],
                }
            )
        else:
            results.append(
                {
                    "index": idx,
                    "original_name": orig_name,
                    "output_name": None,
                    "success": False,
                    "error": res.get("error", "Unknown error"),
                    "code": None,
                    "stats": None,
                }
            )

    return {
        "summary": {
            "total": len(results),
            "succeeded": success_counter,
            "failed": len(results) - success_counter,
        },
        "results": results,
    }


class ZipItem(BaseModel):
    name: str
    content: str


class ZipRequest(BaseModel):
    files: List[ZipItem]


@app.post("/api/download-zip")
async def api_download_zip(payload: ZipRequest):
    if not payload.files:
        raise HTTPException(status_code=400, detail="No files to zip.")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in payload.files:
            safe_name = item.name.replace("/", "_").replace("\\", "_")
            zf.writestr(safe_name, item.content)
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="sttar_deobfuscated_scripts.zip"'},
    )
