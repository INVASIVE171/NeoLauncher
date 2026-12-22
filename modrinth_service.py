from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlencode
from urllib.request import Request, urlopen


MODRINTH_API_BASE = "https://api.modrinth.com/v2"
USER_AGENT = "INVASIVE171/NeoLauncher/1.4.3 (github.com/INVASIVE171/NeoLauncher)"

PROJECT_TYPE_TO_FOLDER = {
    "mod": "mods",
    "resourcepack": "resourcepacks",
    "shader": "shaderpacks",
}


def _mr_get_json(url: str, timeout: int = 18) -> Any:
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download_file(url: str, dest: Path, timeout: int = 45) -> None:
    import ssl
    import subprocess

    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(f"{dest.name}.{os.getpid()}.part")
    try:
        req = Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(req, timeout=timeout) as resp, open(part, "wb") as out:
                shutil.copyfileobj(resp, out)
        except Exception as exc:
            err_s = str(exc)
            if "CERTIFICATE_VERIFY_FAILED" in err_s or isinstance(exc, ssl.SSLError):
                # Fallback to Windows curl.exe (uses native Schannel cert store)
                part.unlink(missing_ok=True)
                subprocess.run(
                    ["curl.exe", "-fsSL", "-A", USER_AGENT, "-o", str(part), url],
                    check=True,
                    timeout=timeout,
                    creationflags=0x08000000 if os.name == "nt" else 0,
                )
            else:
                raise
        os.replace(part, dest)
    except Exception:
        part.unlink(missing_ok=True)
        raise


def search_modrinth(
    query: str = "",
    mc_version: str = "",
    mod_loader: str = "",
    project_type: str = "mod",
    index: int = 0,
    limit: int = 24,
) -> dict[str, Any]:
    facets: list[list[str]] = [[f"project_type:{project_type or 'mod'}"]]
    if mc_version:
        facets.append([f"versions:{mc_version}"])
    if mod_loader and project_type == "mod":
        facets.append([f"categories:{mod_loader.lower()}"])

    params = {
        "query": query or "",
        "facets": json.dumps(facets),
        "index": "relevance" if query else "downloads",
        "offset": max(0, int(index or 0)),
        "limit": max(1, min(50, int(limit or 24))),
    }
    url = f"{MODRINTH_API_BASE}/search?{urlencode(params)}"
    data = _mr_get_json(url)
    hits = data.get("hits") or []

    items = []
    for h in hits:
        items.append(
            {
                "id": h.get("project_id") or "",
                "slug": h.get("slug") or "",
                "title": h.get("title") or "",
                "description": h.get("description") or "",
                "author": h.get("author") or "",
                "downloads": int(h.get("downloads") or 0),
                "iconUrl": h.get("icon_url") or "",
                "projectType": h.get("project_type") or project_type,
                "categories": h.get("categories") or [],
                "latestVersion": h.get("latest_version") or "",
                "pageUrl": f"https://modrinth.com/{h.get('project_type') or project_type}/{h.get('slug') or h.get('project_id')}",
            }
        )
    return {
        "ok": True,
        "items": items,
        "totalHits": int(data.get("total_hits") or len(items)),
        "offset": int(data.get("offset") or 0),
    }


def get_modrinth_versions(
    project_id: str,
    mc_version: str = "",
    mod_loader: str = "",
    project_type: str = "mod",
) -> list[dict[str, Any]]:
    params: dict[str, str] = {}
    if mc_version:
        params["game_versions"] = json.dumps([mc_version])
    if mod_loader and project_type == "mod":
        params["loaders"] = json.dumps([mod_loader.lower()])
    qs = f"?{urlencode(params)}" if params else ""
    url = f"{MODRINTH_API_BASE}/project/{project_id}/version{qs}"
    versions = _mr_get_json(url)
    out = []
    for v in versions[:25]:
        files = v.get("files") or []
        primary = next((f for f in files if f.get("primary")), files[0] if files else None)
        if not primary:
            continue
        out.append(
            {
                "id": v.get("id") or "",
                "name": v.get("name") or v.get("version_number") or "",
                "versionNumber": v.get("version_number") or "",
                "gameVersions": v.get("game_versions") or [],
                "loaders": v.get("loaders") or [],
                "fileName": primary.get("filename") or "",
                "downloadUrl": primary.get("url") or "",
                "sizeBytes": int(primary.get("size") or 0),
                "datePublished": v.get("date_published") or "",
            }
        )
    return out


def install_modrinth_item(
    mc_dir: Path,
    profile_name: str,
    project_id: str,
    version_id: str = "",
    mc_version: str = "",
    mod_loader: str = "",
    project_type: str = "mod",
    on_progress: Optional[Callable[[str, int], None]] = None,
) -> dict[str, Any]:
    def prog(msg: str, pct: int) -> None:
        if on_progress:
            on_progress(msg, pct)

    prog("Получение информации о файле Modrinth...", 20)
    if version_id:
        v = _mr_get_json(f"{MODRINTH_API_BASE}/version/{version_id}")
        files = v.get("files") or []
        primary = next((f for f in files if f.get("primary")), files[0] if files else None)
        if not primary or not primary.get("url"):
            raise RuntimeError("В выбранной версии Modrinth нет файла для скачивания")
        dl_url = primary["url"]
        fname = primary["filename"]
    else:
        versions = get_modrinth_versions(project_id, mc_version, mod_loader, project_type)
        if not versions:
            raise RuntimeError("Не найдено совместимых версий на Modrinth для выбранных фильтров.")
        dl_url = versions[0]["downloadUrl"]
        fname = versions[0]["fileName"]

    folder_name = PROJECT_TYPE_TO_FOLDER.get(project_type, "mods")
    profile_dir = mc_dir / "versions" / profile_name
    target_dir = profile_dir / folder_name if profile_dir.exists() else mc_dir / folder_name
    dest = target_dir / fname

    prog(f"Загрузка {fname}...", 55)
    _download_file(dl_url, dest)
    prog(f"Установлено: {fname}", 100)
    return {
        "ok": True,
        "profileName": profile_name,
        "fileName": fname,
        "path": str(dest),
        "folder": folder_name,
    }
