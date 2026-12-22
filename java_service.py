from __future__ import annotations

import json
import os
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.request import Request, urlopen


ADOPTIUM_API_BASE = "https://api.adoptium.net/v3"


def _safe_extract_zip(zf: zipfile.ZipFile, dest_dir: Path) -> None:
    dest_resolved = dest_dir.resolve()
    dest_resolved.mkdir(parents=True, exist_ok=True)
    for member in zf.infolist():
        target = (dest_resolved / member.filename).resolve()
        if target != dest_resolved and dest_resolved not in target.parents:
            raise RuntimeError(f"Небезопасный путь в архиве Java: {member.filename}")
    zf.extractall(dest_resolved)


def get_adoptium_jre_info(major_version: int) -> dict[str, Any]:
    url = (
        f"{ADOPTIUM_API_BASE}/assets/latest/{int(major_version)}/hotspot"
        "?architecture=x64&image_type=jre&os=windows&vendor=eclipse"
    )
    req = Request(url, headers={"User-Agent": "NeoLauncher/1.4.3", "Accept": "application/json"})
    with urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not isinstance(data, list) or not data:
        raise RuntimeError(f"Не найден релиз Java {major_version} для Windows x64")
    pkg = (data[0].get("binary") or {}).get("package") or {}
    dl_url = pkg.get("link") or ""
    if not dl_url:
        raise RuntimeError(f"В ответе Adoptium нет ссылки на Java {major_version}")
    return {
        "major": int(major_version),
        "versionName": (data[0].get("version") or {}).get("openjdk_version") or str(major_version),
        "downloadUrl": dl_url,
        "fileName": pkg.get("name") or f"temurin-{major_version}.zip",
        "sizeBytes": int(pkg.get("size") or 0),
    }


def install_adoptium_java(
    mc_dir: Path,
    major_version: int,
    on_progress: Optional[Callable[[str, int], None]] = None,
) -> dict[str, Any]:
    def prog(msg: str, pct: int) -> None:
        if on_progress:
            on_progress(msg, pct)

    major = int(major_version)
    if major not in (8, 11, 16, 17, 21, 25):
        raise ValueError(f"Неподдерживаемая версия Java: {major}. Поддерживаются 8, 17, 21, 25.")

    prog(f"Поиск последней Eclipse Temurin Java {major}...", 10)
    info = get_adoptium_jre_info(major)
    dl_url = info["downloadUrl"]
    total_size = info["sizeBytes"]

    target_root = mc_dir / "runtime" / f"temurin-{major}"
    tmp_root = Path(tempfile.mkdtemp(prefix=f"neolauncher_java{major}_"))
    archive_path = tmp_root / info["fileName"]

    try:
        prog(f"Загрузка Java {major} ({info['versionName']})...", 20)
        req = Request(dl_url, headers={"User-Agent": "NeoLauncher/1.4.3"})
        downloaded = 0
        with urlopen(req, timeout=60) as resp, open(archive_path, "wb") as out:
            if not total_size:
                try:
                    total_size = int(resp.headers.get("Content-Length") or 0)
                except (ValueError, TypeError):
                    total_size = 0
            while True:
                chunk = resp.read(131072)
                if not chunk:
                    break
                out.write(chunk)
                downloaded += len(chunk)
                if total_size > 0:
                    pct = 20 + int((downloaded / total_size) * 55)
                    prog(
                        f"Загрузка Java {major}: {downloaded // (1024 * 1024)}/{max(1, total_size // (1024 * 1024))} МБ",
                        min(75, pct),
                    )

        prog(f"Распаковка Java {major}...", 80)
        extract_dir = tmp_root / "extracted"
        with zipfile.ZipFile(archive_path, "r") as zf:
            _safe_extract_zip(zf, extract_dir)

        java_exes = list(extract_dir.rglob("java.exe"))
        if not java_exes:
            raise RuntimeError("В архиве Java не найден java.exe")
        jdk_root = java_exes[0].parent.parent

        if target_root.exists():
            shutil.rmtree(target_root, ignore_errors=True)
        target_root.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(jdk_root, target_root)

        installed_exe = next(target_root.rglob("java.exe"), None)
        if not installed_exe:
            raise RuntimeError("Ошибка установки: java.exe не найден после копирования")

        prog(f"Java {major} готова!", 100)
        return {
            "ok": True,
            "major": major,
            "versionName": info["versionName"],
            "javaPath": str(installed_exe),
        }
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


def find_installed_java_for_major(mc_dir: Path, major_version: int, prefer_console: bool = True) -> Optional[str]:
    exe_name = "java.exe" if prefer_console else "javaw.exe"
    target = mc_dir / "runtime" / f"temurin-{int(major_version)}"
    if target.exists():
        for cand in target.rglob(exe_name):
            return str(cand)
    return None


def ensure_java_for_major(
    mc_dir: Path,
    major_version: int,
    prefer_console: bool = True,
    on_progress: Optional[Callable[[str, int], None]] = None,
) -> str:
    existing = find_installed_java_for_major(mc_dir, major_version, prefer_console=prefer_console)
    if existing:
        return existing
    res = install_adoptium_java(mc_dir, major_version, on_progress=on_progress)
    exe_path = Path(res["javaPath"])
    if not prefer_console:
        javaw = exe_path.with_name("javaw.exe")
        if javaw.exists():
            return str(javaw)
    return str(exe_path)
