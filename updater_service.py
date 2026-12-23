from __future__ import annotations

import hashlib
import html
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
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen


APP_VERSION = "1.4.4"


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


def _curl_get_text(url: str, timeout: int = 15, accept: str = "*/*") -> tuple[str, str]:
    """Fallback using Windows curl.exe (native Schannel cert store)."""
    marker = "\n__NEO_FINAL_URL__:"
    proc = subprocess.run(
        [
            "curl.exe",
            "-fsSL",
            "-A",
            f"NeoLauncher/{APP_VERSION}",
            "-H",
            f"Accept: {accept}",
            "-w",
            f"{marker}%{{url_effective}}",
            url,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=0x08000000 if os.name == "nt" else 0,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"curl failed ({proc.returncode}): {proc.stderr.strip()[:200]}")
    out = proc.stdout
    if marker in out:
        body, final_url = out.rsplit(marker, 1)
        return final_url.strip(), body
    return url, out


def _get_json(url: str, timeout: int = 12) -> Any:
    req = Request(
        url,
        headers={
            "User-Agent": f"NeoLauncher/{APP_VERSION}",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except HTTPError:
        raise
    except Exception as exc:
        if "CERTIFICATE_VERIFY_FAILED" in str(exc) or "SSL" in str(exc):
            _, body = _curl_get_text(url, timeout=timeout, accept="application/vnd.github+json")
            return json.loads(body)
        raise


def _get_text(url: str, timeout: int = 12) -> tuple[str, str]:
    req = Request(
        url,
        headers={
            "User-Agent": f"Mozilla/5.0 NeoLauncher/{APP_VERSION}",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            return resp.geturl(), resp.read().decode("utf-8", errors="replace")
    except HTTPError:
        raise
    except Exception as exc:
        if "CERTIFICATE_VERIFY_FAILED" in str(exc) or "SSL" in str(exc):
            return _curl_get_text(
                url,
                timeout=timeout,
                accept="text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            )
        raise


def _strip_html(raw: str) -> str:
    txt = re.sub(r"<br\s*/?>", "\n", raw, flags=re.IGNORECASE)
    txt = re.sub(r"</p\s*>", "\n", txt, flags=re.IGNORECASE)
    txt = re.sub(r"<[^>]+>", "", txt)
    txt = html.unescape(txt)
    lines = [line.strip() for line in txt.splitlines()]
    return "\n".join(line for line in lines if line)


def _fetch_latest_release_web(repo: str) -> Optional[dict[str, Any]]:
    """Fallback to github.com HTML endpoints when api.github.com rate-limits anonymous IPs."""
    final_url, body = _get_text(f"https://github.com/{repo}/releases/latest")
    m_tag = re.search(r"/releases/tag/([^/?#]+)", final_url)
    tag = unquote(m_tag.group(1)) if m_tag else ""
    if not tag:
        _, rels_html = _get_text(f"https://github.com/{repo}/releases")
        m_rel = re.search(rf'href="/{re.escape(repo)}/releases/tag/([^"/?#]+)"', rels_html)
        if not m_rel:
            return None
        tag = unquote(m_rel.group(1))
        final_url, body = _get_text(f"https://github.com/{repo}/releases/tag/{tag}")

    assets: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    try:
        _, assets_html = _get_text(f"https://github.com/{repo}/releases/expanded_assets/{tag}")
    except Exception:
        assets_html = body

    pattern = rf'href="(/{re.escape(repo)}/releases/download/[^"]+/([^"/?#]+))"'
    for rel_href, fname in re.findall(pattern, assets_html):
        dl_url = f"https://github.com{rel_href}"
        if dl_url in seen_urls:
            continue
        seen_urls.add(dl_url)
        assets.append({"name": unquote(fname), "browser_download_url": dl_url})

    notes = ""
    m_notes = re.search(r'<div[^>]*class="[^"]*markdown-body[^"]*"[^>]*>(.*?)</div>', body, flags=re.DOTALL)
    if m_notes:
        notes = _strip_html(m_notes.group(1))

    return {
        "tag_name": tag,
        "name": tag,
        "body": notes,
        "html_url": final_url if "/releases/tag/" in final_url else f"https://github.com/{repo}/releases/tag/{tag}",
        "zipball_url": f"https://github.com/{repo}/archive/refs/tags/{tag}.zip",
        "assets": assets,
    }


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
    is_default_github = base == "https://api.github.com"

    try:
        release = _get_json(f"{base}/repos/{repo}/releases/latest")
    except HTTPError as exc:
        if exc.code == 404:
            try:
                rels = _get_json(f"{base}/repos/{repo}/releases?per_page=1")
                if isinstance(rels, list) and rels:
                    release = rels[0]
            except Exception:
                pass
        elif is_default_github and exc.code in (403, 429, 500, 502, 503):
            try:
                release = _fetch_latest_release_web(repo)
            except Exception:
                release = None
        if release is None:
            if exc.code == 404:
                return {"ok": False, "error": f"В репозитории {repo} пока нет релизов (Releases)."}
            return {"ok": False, "error": f"Ошибка GitHub API ({exc.code})"}
    except Exception as exc:
        if is_default_github:
            try:
                release = _fetch_latest_release_web(repo)
            except Exception:
                release = None
        if release is None:
            return {"ok": False, "error": f"Не удалось проверить обновления: {exc}"}

    if release is None:
        return {"ok": False, "error": f"В репозитории {repo} пока нет релизов (Releases)."}

    tag = str(release.get("tag_name") or release.get("name") or "").strip()
    if not tag:
        return {"ok": False, "error": "У релиза не указан тег версии."}

    assets = release.get("assets") or []
    is_frozen = bool(getattr(sys, "frozen", False))

    chosen_url = ""
    chosen_kind = "source_zip"
    chosen_name = ""
    chosen_sha256 = ""

    def _extract_sha256(asset_obj: dict[str, Any]) -> str:
        dig = str(asset_obj.get("digest") or "").strip().lower()
        if dig.startswith("sha256:"):
            return dig[7:]
        return ""

    # Prefer tailored assets depending on runtime mode
    for a in assets:
        aname = str(a.get("name") or "").lower()
        dl = str(a.get("browser_download_url") or "")
        if not dl:
            continue
        if (
            is_frozen
            and aname.endswith(".zip")
            and ("portable" in aname or "win" in aname or "exe" in aname)
            and "installer" not in aname
            and "app" not in aname
        ):
            chosen_url = dl
            chosen_kind = "exe_zip"
            chosen_name = a["name"]
            chosen_sha256 = _extract_sha256(a)
            break
        if not is_frozen and aname.endswith(".zip") and ("app" in aname or "update" in aname or "source" in aname):
            chosen_url = dl
            chosen_kind = "app_zip"
            chosen_name = a["name"]
            chosen_sha256 = _extract_sha256(a)
            break

    # Secondary fallback: for frozen mode, NeoLauncherSetup.exe; for source mode, GitHub zipball
    if not chosen_url and is_frozen:
        for a in assets:
            aname = str(a.get("name") or "").lower()
            if aname.endswith(".exe") and "setup" in aname:
                chosen_url = str(a.get("browser_download_url") or "")
                chosen_kind = "setup_exe"
                chosen_name = a["name"]
                chosen_sha256 = _extract_sha256(a)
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
        "expectedSha256": chosen_sha256,
        "canSelfUpdate": bool(chosen_url) and (not is_frozen or chosen_kind in ("exe_zip", "setup_exe")),
    }


def _safe_extract_zip(zf: zipfile.ZipFile, dest_dir: Path) -> None:
    """Extract zip archive safely, blocking zip-slip path traversal."""
    dest_resolved = dest_dir.resolve()
    dest_resolved.mkdir(parents=True, exist_ok=True)
    for member in zf.infolist():
        target = (dest_resolved / member.filename).resolve()
        if target != dest_resolved and dest_resolved not in target.parents:
            raise RuntimeError(f"Небезопасный путь в архиве обновления: {member.filename}")
    zf.extractall(dest_resolved)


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


def _validate_update_url(url: str) -> None:
    parsed = urlparse(str(url or "").strip())
    if parsed.scheme.lower() != "https":
        raise RuntimeError("Обновление разрешено скачивать только по HTTPS.")
    host = (parsed.hostname or "").lower()
    allowed = (
        host == "github.com"
        or host == "api.github.com"
        or host.endswith(".githubusercontent.com")
    )
    if not allowed:
        raise RuntimeError(f"Недоверенный источник обновления: {host}")


def _verify_sha256(file_path: Path, expected_sha256: str) -> None:
    exp = str(expected_sha256 or "").strip().lower()
    if exp.startswith("sha256:"):
        exp = exp[7:]
    if not exp:
        return
    h = hashlib.sha256()
    with open(file_path, "rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    actual = h.hexdigest().lower()
    if actual != exp:
        raise RuntimeError(f"Проверка целостности SHA256 не пройдена ({actual[:12]} != {exp[:12]}).")


def _ps_single_quote(val: str) -> str:
    return "'" + str(val).replace("'", "''") + "'"


def download_and_prepare_update(
    download_url: str,
    download_kind: str,
    app_dir: Path,
    on_progress: Optional[Callable[[str, int], None]] = None,
    expected_sha256: str = "",
) -> dict[str, Any]:
    def prog(msg: str, pct: int) -> None:
        if on_progress:
            on_progress(msg, pct)

    _validate_update_url(download_url)

    is_frozen = bool(getattr(sys, "frozen", False))
    prog("Загрузка обновления с GitHub...", 20)

    tmp_root = Path(tempfile.mkdtemp(prefix="neolauncher_upd_"))
    dl_file = tmp_root / ("setup.exe" if download_kind == "setup_exe" else "update.zip")

    req = Request(
        download_url,
        headers={"User-Agent": f"NeoLauncher/{APP_VERSION}", "Accept": "*/*"},
    )
    try:
        with urlopen(req, timeout=60) as resp, open(dl_file, "wb") as out:
            shutil.copyfileobj(resp, out)
    except Exception as exc:
        if "CERTIFICATE_VERIFY_FAILED" in str(exc) or "SSL" in str(exc):
            subprocess.run(
                ["curl.exe", "-fsSL", "-A", f"NeoLauncher/{APP_VERSION}", "-o", str(dl_file), download_url],
                check=True,
                timeout=60,
                creationflags=0x08000000 if os.name == "nt" else 0,
            )
        else:
            raise

    if expected_sha256:
        prog("Проверка целостности SHA256...", 45)
        try:
            _verify_sha256(dl_file, expected_sha256)
        except Exception:
            shutil.rmtree(tmp_root, ignore_errors=True)
            raise

    if download_kind == "setup_exe":
        prog("Запуск установщика обновления...", 90)
        subprocess.Popen([str(dl_file)], close_fds=True)
        return {"ok": True, "restartRequired": True, "exitNow": True}

    prog("Распаковка файлов обновления...", 55)
    ext_dir = tmp_root / "extracted"
    with zipfile.ZipFile(dl_file, "r") as zf:
        _safe_extract_zip(zf, ext_dir)
    payload_root = _find_payload_root(ext_dir)

    if not is_frozen:
        if not (payload_root / "main.py").exists():
            raise RuntimeError("В архиве обновления не найден main.py")
        prog("Создание резервной копии и применение обновления...", 80)
        backup_dir = tmp_root / "backup"
        backup_dir.mkdir(parents=True, exist_ok=True)
        file_names = (
            "main.py",
            "launcher_core.py",
            "curseforge_service.py",
            "modrinth_service.py",
            "java_service.py",
            "ssl_helper.py",
            "updater_service.py",
            "app_meta.json",
        )
        dir_names = ("ui", "assets")

        try:
            for item_name in file_names:
                dst = app_dir / item_name
                if dst.is_file():
                    shutil.copy2(dst, backup_dir / item_name)
                src = payload_root / item_name
                if src.is_file():
                    shutil.copy2(src, dst)
            for dir_name in dir_names:
                src_d = payload_root / dir_name
                if src_d.is_dir():
                    dst_d = app_dir / dir_name
                    bak_d = backup_dir / dir_name
                    if dst_d.exists():
                        shutil.copytree(dst_d, bak_d)
                        shutil.rmtree(dst_d)
                    shutil.copytree(src_d, dst_d)
        except Exception as exc:
            # Rollback from backup if any copy failed
            for item_name in file_names:
                bak = backup_dir / item_name
                if bak.is_file():
                    shutil.copy2(bak, app_dir / item_name)
            for dir_name in dir_names:
                bak_d = backup_dir / dir_name
                if bak_d.is_dir():
                    dst_d = app_dir / dir_name
                    if dst_d.exists():
                        shutil.rmtree(dst_d, ignore_errors=True)
                    shutil.copytree(bak_d, dst_d)
            shutil.rmtree(tmp_root, ignore_errors=True)
            raise RuntimeError(f"Ошибка применения обновления (выполнен откат): {exc}") from exc

        shutil.rmtree(tmp_root, ignore_errors=True)
        prog("Обновление установлено! Перезапуск...", 100)
        return {"ok": True, "restartRequired": True, "relaunchExe": sys.executable, "relaunchArgs": [str(app_dir / "main.py")]}

    # Frozen PyInstaller mode: replace dist\NeoLauncher via detached PowerShell script after exit
    exe_dir = Path(sys.executable).resolve().parent
    if not (payload_root / "NeoLauncher.exe").exists():
        raise RuntimeError("В релизе не найден архив с NeoLauncher.exe для автообновления. Скачайте релиз вручную с GitHub.")

    ps_script = tmp_root / "apply_update.ps1"
    ps_src = _ps_single_quote(f"{payload_root}\\*")
    ps_dst = _ps_single_quote(str(exe_dir))
    ps_exe = _ps_single_quote(f"{exe_dir}\\NeoLauncher.exe")
    ps_tmp = _ps_single_quote(str(tmp_root))
    ps_script.write_text(
        f"""
$pidToWait = {os.getpid()}
while (Get-Process -Id $pidToWait -ErrorAction SilentlyContinue) {{ Start-Sleep -Milliseconds 300 }}
Start-Sleep -Milliseconds 400
Copy-Item -LiteralPath (Get-Item -Path {ps_src}).FullName -Destination {ps_dst} -Recurse -Force
Start-Process -FilePath {ps_exe} -WorkingDirectory {ps_dst}
Remove-Item -LiteralPath {ps_tmp} -Recurse -Force -ErrorAction SilentlyContinue
""".strip(),
        encoding="utf-8",
    )
    prog("Перезапуск для установки обновления...", 95)
    subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", str(ps_script)],
        creationflags=0x08000000,
    )
    return {"ok": True, "restartRequired": True, "exitNow": True}
