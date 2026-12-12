from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.error import HTTPError
from urllib.request import Request, urlopen


APP_VERSION = "1.2.0"


def load_app_meta(base_dir: Path) -> dict[str, str]:
    meta = {"version": APP_VERSION, "githubRepo": ""}
    meta_path = base_dir / "app_meta.json"
    if meta_path.exists():
        try:
            raw = json.loads(meta_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                if raw.get("version"):
                    meta["version"] = str(raw["version"])
                if raw.get("githubRepo"):
                    meta["githubRepo"] = normalize_github_repo(str(raw["githubRepo"]))
        except Exception:
            pass
    return meta


def normalize_github_repo(raw: str) -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    s = re.sub(r"^https?://(www\.)?github\.com/", "", s, flags=re.IGNORECASE)
    s = s.rstrip("/")
    if s.endswith(".git"):
        s = s[:-4]
    parts = [p for p in s.split("/") if p]
    if len(parts) >= 2:
        return f"{parts[0]}/{parts[1]}"
    return ""


def _parse_ver(v: str) -> tuple[int, int, int, int, str]:
    clean = str(v or "").strip().lstrip("vV").split("+", 1)[0]
    m = re.match(r"^(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:[-.](.+))?$", clean)
    if not m:
        return (0, 0, 0, 0, clean)
    maj = int(m.group(1) or 0)
    min_ = int(m.group(2) or 0)
    pat = int(m.group(3) or 0)
    pre = m.group(4) or ""
    return (maj, min_, pat, 1 if not pre else 0, pre)


def is_newer_version(remote_ver: str, current_ver: str) -> bool:
    pr = _parse_ver(remote_ver)
    pc = _parse_ver(current_ver)
    return (pr[0], pr[1], pr[2], pr[3]) > (pc[0], pc[1], pc[2], pc[3])


def _get_json(url: str, timeout: int = 12) -> Any:
    req = Request(
        url,
        headers={
            "User-Agent": f"NeoLauncher/{APP_VERSION}",
            "Accept": "application/vnd.github+json",
        },
    )
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def check_github_update(
    repo_input: str,
    current_version: str = APP_VERSION,
    api_base: str = "https://api.github.com",
) -> dict[str, Any]:
    repo = normalize_github_repo(repo_input)
    if not repo:
        return {"ok": False, "error": "Укажите GitHub-репозиторий в формате owner/repo"}

    base = api_base.rstrip("/")
    release: Optional[dict[str, Any]] = None

    try:
        release = _get_json(f"{base}/repos/{repo}/releases/latest")
    except HTTPError as exc:
        if exc.code == 404:
            # Try releases list (in case only prerelease exists)
            try:
                rels = _get_json(f"{base}/repos/{repo}/releases?per_page=1")
                if isinstance(rels, list) and rels:
                    release = rels[0]
            except Exception:
                pass
            if release is None:
                return {"ok": False, "error": f"В репозитории {repo} пока нет релизов (Releases)."}
        else:
            return {"ok": False, "error": f"Ошибка GitHub API ({exc.code})"}
    except Exception as exc:
        return {"ok": False, "error": f"Не удалось проверить обновления: {exc}"}

    tag = str(release.get("tag_name") or release.get("name") or "").strip()
    if not tag:
        return {"ok": False, "error": "У релиза не указан тег версии."}

    assets = release.get("assets") or []
    is_frozen = bool(getattr(sys, "frozen", False))

    chosen_url = ""
    chosen_kind = "source_zip"
    chosen_name = ""

    # Prefer tailored assets depending on runtime mode
    for a in assets:
        aname = str(a.get("name") or "").lower()
        dl = str(a.get("browser_download_url") or "")
        if not dl:
            continue
        if is_frozen and aname.endswith(".zip") and ("portable" in aname or "neolauncher" in aname) and "installer" not in aname:
            chosen_url = dl
            chosen_kind = "exe_zip"
            chosen_name = a["name"]
            break
        if not is_frozen and aname.endswith(".zip") and ("app" in aname or "update" in aname or "source" in aname):
            chosen_url = dl
            chosen_kind = "app_zip"
            chosen_name = a["name"]
            break

    # Secondary fallback: for frozen mode, NeoLauncherSetup.exe; for source mode, GitHub zipball
    if not chosen_url and is_frozen:
        for a in assets:
            aname = str(a.get("name") or "").lower()
            if aname.endswith(".exe") and "setup" in aname:
                chosen_url = str(a.get("browser_download_url") or "")
                chosen_kind = "setup_exe"
                chosen_name = a["name"]
                break

    if not chosen_url:
        chosen_url = str(release.get("zipball_url") or "")
        chosen_kind = "source_zip"
        chosen_name = f"{repo.replace('/', '-')}-{tag}.zip"

    has_update = is_newer_version(tag, current_version)
    return {
        "ok": True,
        "repo": repo,
        "currentVersion": current_version,
        "latestVersion": tag.lstrip("vV"),
        "tagName": tag,
        "hasUpdate": has_update,
        "notes": str(release.get("body") or "").strip(),
        "htmlUrl": str(release.get("html_url") or f"https://github.com/{repo}/releases"),
        "downloadUrl": chosen_url,
        "downloadKind": chosen_kind,
        "assetName": chosen_name,
        "canSelfUpdate": bool(chosen_url) and (not is_frozen or chosen_kind in ("exe_zip", "setup_exe")),
    }


def _find_payload_root(extract_dir: Path) -> Path:
    """Handle GitHub zipballs (single top-level folder) or flat app.zip."""
    if (extract_dir / "main.py").exists() or (extract_dir / "NeoLauncher.exe").exists():
        return extract_dir
    for child in extract_dir.iterdir():
        if child.is_dir():
            if (child / "main.py").exists() or (child / "NeoLauncher.exe").exists():
                return child
            # Check nested NeoLauncher/ folder inside portable zip
            nested = child / "NeoLauncher"
            if nested.is_dir() and ((nested / "NeoLauncher.exe").exists() or (nested / "main.py").exists()):
                return nested
    return extract_dir


def download_and_prepare_update(
    download_url: str,
    download_kind: str,
    app_dir: Path,
    on_progress: Optional[Callable[[str, int], None]] = None,
) -> dict[str, Any]:
    def prog(msg: str, pct: int) -> None:
        if on_progress:
            on_progress(msg, pct)

    is_frozen = bool(getattr(sys, "frozen", False))
    prog("Загрузка обновления с GitHub...", 20)

    tmp_root = Path(tempfile.mkdtemp(prefix="neolauncher_upd_"))
    dl_file = tmp_root / ("setup.exe" if download_kind == "setup_exe" else "update.zip")

    req = Request(
        download_url,
        headers={"User-Agent": f"NeoLauncher/{APP_VERSION}", "Accept": "*/*"},
    )
    with urlopen(req, timeout=60) as resp, open(dl_file, "wb") as out:
        shutil.copyfileobj(resp, out)

    if download_kind == "setup_exe":
        prog("Запуск установщика обновления...", 90)
        subprocess.Popen([str(dl_file)], close_fds=True)
        return {"ok": True, "restartRequired": True, "exitNow": True}

    prog("Распаковка файлов обновления...", 55)
    ext_dir = tmp_root / "extracted"
    with zipfile.ZipFile(dl_file, "r") as zf:
        zf.extractall(ext_dir)
    payload_root = _find_payload_root(ext_dir)

    if not is_frozen:
        if not (payload_root / "main.py").exists():
            raise RuntimeError("В архиве обновления не найден main.py")
        prog("Применение обновления...", 85)
        for item_name in ("main.py", "launcher_core.py", "curseforge_service.py", "updater_service.py", "app_meta.json"):
            src = payload_root / item_name
            if src.is_file():
                shutil.copy2(src, app_dir / item_name)
        for dir_name in ("ui", "assets"):
            src_d = payload_root / dir_name
            if src_d.is_dir():
                dst_d = app_dir / dir_name
                if dst_d.exists():
                    shutil.rmtree(dst_d)
                shutil.copytree(src_d, dst_d)
        shutil.rmtree(tmp_root, ignore_errors=True)
        prog("Обновление установлено! Перезапуск...", 100)
        return {"ok": True, "restartRequired": True, "relaunchExe": sys.executable, "relaunchArgs": [str(app_dir / "main.py")]}

    # Frozen PyInstaller mode: replace dist\NeoLauncher via detached PowerShell script after exit
    exe_dir = Path(sys.executable).resolve().parent
    if not (payload_root / "NeoLauncher.exe").exists():
        raise RuntimeError("В релизе не найден архив с NeoLauncher.exe для автообновления. Скачайте релиз вручную с GitHub.")

    ps_script = tmp_root / "apply_update.ps1"
    ps_script.write_text(
        f"""
$pidToWait = {os.getpid()}
while (Get-Process -Id $pidToWait -ErrorAction SilentlyContinue) {{ Start-Sleep -Milliseconds 300 }}
Start-Sleep -Milliseconds 400
Copy-Item -Path "{payload_root}\\*" -Destination "{exe_dir}" -Recurse -Force
Start-Process -FilePath "{exe_dir}\\NeoLauncher.exe" -WorkingDirectory "{exe_dir}"
Remove-Item -Path "{tmp_root}" -Recurse -Force -ErrorAction SilentlyContinue
""".strip(),
        encoding="utf-8",
    )
    prog("Перезапуск для установки обновления...", 95)
    subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", str(ps_script)],
        creationflags=0x08000000,
    )
    return {"ok": True, "restartRequired": True, "exitNow": True}
