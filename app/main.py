from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import Optional
import os, tempfile, zipfile, io, re, shutil, uuid, httpx

BASE = Path(__file__).resolve().parent
STATIC = BASE / "static"
WORK = Path(tempfile.gettempdir()) / "repolingo"
WORK.mkdir(exist_ok=True)

app = FastAPI(title="RepoLingo", version="1.0.0")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

class ImportRequest(BaseModel):
    repo_url: str
    github_token: Optional[str] = None

class TranslateRequest(BaseModel):
    project_id: str
    target_language: str = "简体中文"
    engine: str = "google"
    api_key: Optional[str] = None
    endpoint: Optional[str] = None
    model: Optional[str] = None

TEXT_EXTENSIONS = {".md", ".markdown", ".rst", ".txt", ".html", ".htm", ".xml", ".json", ".yaml", ".yml", ".toml", ".csv", ".po"}
SKIP_DIRS = {".git", "node_modules", "vendor", ".venv", "venv", "__pycache__", "dist", "build"}
SKIP_NAMES = {"LICENSE", "LICENSE.md", "LICENSE.txt", "NOTICE", "CHANGELOG", "CHANGELOG.md"}
MAX_FILE_BYTES = 1_000_000

def repo_parts(url):
    m = re.match(r"^https?://github\.com/([^/]+)/([^/#?]+)", url.strip())
    if not m: raise ValueError("无效GitHub仓库地址")
    return m.group(1), m.group(2).removesuffix(".git")

@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")

@app.post("/api/import")
async def import_repo(req: ImportRequest):
    try:
        owner, repo = repo_parts(req.repo_url)
    except ValueError as e:
        raise HTTPException(400, str(e))
    headers = {"Accept": "application/vnd.github+json"}
    if req.github_token:
        headers["Authorization"] = f"Bearer {req.github_token}"
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        meta = await client.get(f"https://api.github.com/repos/{owner}/{repo}", headers=headers)
        if meta.status_code == 404: raise HTTPException(404, "仓库不存在或令牌无权限")
        if meta.status_code == 403: raise HTTPException(403, "GitHub请求受限")
        if meta.is_error: raise HTTPException(meta.status_code, "读取仓库失败")
        info = meta.json()
        branch = info.get("default_branch") or "main"
        archive = await client.get(f"https://api.github.com/repos/{owner}/{repo}/zipball/{branch}", headers=headers)
        if archive.is_error: raise HTTPException(archive.status_code, "下载仓库失败")
    project_id = uuid.uuid4().hex[:12]
    dest = WORK / project_id
    dest.mkdir()
    try:
        with zipfile.ZipFile(io.BytesIO(archive.content)) as z:
            members = z.infolist()
            if len(members) > 10000: raise HTTPException(413, "文件数量过多")
            if sum(x.file_size for x in members) > 100 * 1024 * 1024: raise HTTPException(413, "仓库超过100MB")
            for item in members:
                parts = Path(item.filename).parts
                if not parts or any(p in SKIP_DIRS for p in parts): continue
                if item.is_dir(): continue
                rel = Path(*parts[1:]) if len(parts) > 1 else Path(parts[0])
                if not str(rel) or rel.is_absolute() or ".." in rel.parts: continue
                out = dest / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                with z.open(item) as src, open(out, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    except zipfile.BadZipFile:
        shutil.rmtree(dest, ignore_errors=True)
        raise HTTPException(400, "无效ZIP")
    candidates = []
    for p in dest.rglob("*"):
        if p.is_file() and p.suffix.lower() in TEXT_EXTENSIONS and p.name.upper() not in SKIP_NAMES and p.stat().st_size <= MAX_FILE_BYTES:
            candidates.append({"path": str(p.relative_to(dest)), "bytes": p.stat().st_size})
    return {"project_id": project_id, "name": info.get("full_name"), "description": info.get("description"), "branch": branch, "files": candidates, "count": len(candidates)}

def protect_markdown(text):
    tokens = {}
    def hold(match):
        key = f"RLPROTECT{len(tokens)}TOKEN"
        tokens[key] = match.group(0)
        return key
    patterns = [r"```[\s\S]*?```", r"~~~[\s\S]*?~~~", r"`[^`\n]+`", r"https?://[^\s)>\]]+", r"<[^>\n]+>", r"(?<=\]\()[^)]+(?=\))"]
    for pat in patterns:
        text = re.sub(pat, hold, text)
    return text, tokens

def restore(text, tokens):
    for k, v in tokens.items(): text = text.replace(k, v)
    return text

async def translate_text(text, engine, api_key, endpoint, model, target):
    lang_map = {"简体中文":"zh-CN","繁體中文":"zh-TW","英语":"en","日语":"ja","韩语":"ko","法语":"fr","德语":"de","西班牙语":"es","俄语":"ru"}
    target_code = lang_map.get(target,"zh-CN")
    if engine == "google":
        async with httpx.AsyncClient(timeout=40) as c:
            r = await c.get("https://translate.googleapis.com/translate_a/single",params={"client":"gtx","sl":"auto","tl":target_code,"dt":"t","q":text})
            r.raise_for_status()
            data = r.json()
            return "".join(p[0] for p in data[0] if p and p[0])
    if engine == "libre":
        url = (endpoint or "https://libretranslate.com/translate").rstrip("/")
        payload = {"q":text,"source":"auto","target":target_code,"format":"text"}
        if api_key: payload["api_key"]=api_key
        async with httpx.AsyncClient(timeout=60) as c:
            r=await c.post(url,json=payload);r.raise_for_status()
            return r.json()["translatedText"]
    if engine == "deepl":
        if not api_key: raise ValueError("需要DeepL API Key")
        deepl_lang={"简体中文":"ZH","繁體中文":"ZH","英语":"EN","日语":"JA","韩语":"KO","法语":"FR","德语":"DE","西班牙语":"ES","俄语":"RU"}.get(target,"ZH")
        url = endpoint or "https://api-free.deepl.com/v2/translate"
        async with httpx.AsyncClient(timeout=60) as c:
            r=await c.post(url,data={"text":text,"target_lang":deepl_lang},headers={"Authorization":f"DeepL-Auth-Key {api_key}"})
            r.raise_for_status()
            return r.json()["translations"][0]["text"]
    if engine == "openai":
        if not api_key: raise ValueError("需要OpenAI兼容API Key")
        url=(endpoint or "https://api.openai.com/v1").rstrip("/")+"/chat/completions"
        headers={"Authorization":f"Bearer {api_key}","Content-Type":"application/json"}
        body={"model":model or "gpt-4o-mini","temperature":0.1,"messages":[{"role":"system","content":f"Translate to {target}. Keep formatting, return only translation."},{"role":"user","content":text}]}
        async with httpx.AsyncClient(timeout=90) as c:
            r=await c.post(url,headers=headers,json=body);r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
    raise ValueError("不支持的翻译引擎")

async def translate_markdown(content, req):
    protected, tokens = protect_markdown(content)
    chunks = re.split(r"(\n\s*\n)", protected)
    out = []
    for chunk in chunks:
        if not chunk or chunk.isspace() or re.full