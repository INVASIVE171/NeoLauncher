from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import tempfile
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlencode
from urllib.request import Request, urlopen


CF_API_BASE = "https://api.curse.tools/v1/cf"
MOJANG_MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
FABRIC_META_BASE = "https://meta.fabricmc.net/v2"
QUILT_META_BASE = "https://meta.quiltmc.org/v3"
NEOFORGE_VERSIONS_URL = "https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge"
NEOFORGE_MAVEN_BASE = "https://maven.neoforged.net/releases/net/neoforged/neoforge"
FORGE_PROMOS_URL = "https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json"
FORGE_MAVEN_BASE = "https://maven.minecraftforge.net/net/minecraftforge/forge"

LOADER_TO_CF_ID = {
    "forge": 1,
    "fabric": 4,
    "quilt": 5,
    "neoforge": 6,
}

CF_ID_TO_LOADER = {v: k for k, v in LOADER_TO_CF_ID.items()}

CLASS_TO_FOLDER = {
    6: "mods",
    12: "resourcepacks",
    6552: "shaderpacks",
}

BUILTIN_MOD_IDS = {
    "minecraft",
    "java",
    "fabricloader",
    "fabric-loader",
    "quilt_loader",
    "quilt_base",
    "quilted_fabric_loader",
    "forge",
    "neoforge",
    "mixinextras",
}

KNOWN_MOD_ID_TO_CF: dict[str, int] = {
    "fabric-api": 306612,
    "fabric": 306612,
    "quilted_fabric_api": 634179,
    "qsl": 634179,
    "fabric-language-kotlin": 308769,
    "cloth-config": 348521,
    "cloth-config2": 348521,
    "architectury": 419699,
    "geckolib": 388172,
    "geckolib3": 388172,
    "collective": 342584,
    "yet_another_config_lib_v3": 667299,
    "yacl": 667299,
    "owo": 532610,
    "modmenu": 308702,
    "sodium": 394468,
    "balm": 531761,
    "puzzleslib": 495476,
    "curios": 309927,
    "patchouli": 306770,
    "bookshelf": 228525,
    "kotlinforforge": 351264,
    "configured": 457570,
    "libipn": 679177,
    "cicada": 955913,
    "fzzy_config": 1005914,
    "konkrete": 410295,
    "melody": 939124,
    "midnightlib": 488090,
    "moonlight": 499980,
    "iceberg": 520110,
    "prism": 638111,
    "supermartijn642corelib": 454372,
    "supermartijn642configlib": 438332,
    "resourcefullib": 570073,
    "resourcefulconfig": 714059,
    "botarium": 704113,
    "trinkets": 341284,
    "cardinal-components": 318449,
    "cardinal-components-base": 318449,
    "placeholder-api": 460417,
    "iris": 455508,
    "lithium": 360438,
    "ferritecore": 429235,
    "immediatelyfast": 686911,
    "entityculling": 448233,
    "modernfix": 790626,
    "jei": 238222,
    "xaerominimap": 263420,
    "xaeroworldmap": 317780,
    "treeharvester": 389615,
    "inventoryprofilesnext": 495267,
}


def _parse_semver(ver: str) -> tuple[int, int, int, int, str]:
    clean = str(ver or "").strip().split("+", 1)[0]
    m = re.match(r"^v?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:[-.](.+))?$", clean)
    if not m:
        return (0, 0, 0, 0, clean)
    major = int(m.group(1) or 0)
    minor = int(m.group(2) or 0)
    patch = int(m.group(3) or 0)
    pre = m.group(4) or ""
    is_stable = 1 if not pre else 0
    return (major, minor, patch, is_stable, pre)


def _cmp_semver(a: str, b: str) -> int:
    pa = _parse_semver(a)
    pb = _parse_semver(b)
    ta = (pa[0], pa[1], pa[2], pa[3])
    tb = (pb[0], pb[1], pb[2], pb[3])
    if ta != tb:
        return -1 if ta < tb else 1
    if pa[4] == pb[4]:
        return 0
    return -1 if pa[4] < pb[4] else 1


def _satisfies_single(ver: str, expr: str) -> bool:
    e = expr.strip()
    if not e or e == "*":
        return True
    # Fabric uses trailing "-" as a lowest-prerelease bound (e.g. "~26.1-", ">=26.1-"); strip for numeric comparison
    def _clean_bound(raw: str) -> str:
        return raw.rstrip("-")

    if e.startswith(">="):
        return _cmp_semver(ver, _clean_bound(e[2:])) >= 0
    if e.startswith("<="):
        return _cmp_semver(ver, _clean_bound(e[2:])) <= 0
    if e.startswith(">"):
        return _cmp_semver(ver, _clean_bound(e[1:])) > 0
    if e.startswith("<"):
        return _cmp_semver(ver, _clean_bound(e[1:])) < 0
    if e.startswith("^"):
        b = _clean_bound(e[1:])
        base = _parse_semver(b)
        cur = _parse_semver(ver)
        return _cmp_semver(ver, b) >= 0 and cur[0] == base[0]
    if e.startswith("~"):
        b = _clean_bound(e[1:])
        base = _parse_semver(b)
        cur = _parse_semver(ver)
        return _cmp_semver(ver, b) >= 0 and cur[0] == base[0] and cur[1] == base[1]
    if e.startswith("="):
        return _cmp_semver(ver, _clean_bound(e[1:])) == 0
    if e.endswith(".x"):
        prefix = e[:-2]
        return str(ver).startswith(prefix)
    return _cmp_semver(ver, _clean_bound(e)) == 0


def _satisfies_constraint(ver: str, constraint: Any) -> bool:
    if not constraint:
        return True
    if isinstance(constraint, list):
        return any(_satisfies_constraint(ver, c) for c in constraint)
    text = str(constraint).strip()
    if not text or text == "*":
        return True
    parts = [p for p in text.split() if p]
    return all(_satisfies_single(ver, p) for p in parts)


def _pick_best_loader_version(entries: list[dict[str, Any]]) -> str:
    if not entries:
        raise ValueError("Список версий загрузчика пуст.")

    def sort_key(item: dict[str, Any]) -> tuple[int, int, int, int, int]:
        ld = item.get("loader") or item
        ver = str(ld.get("version", "0.0.0"))
        maj, min_, pat, is_st_ver, _ = _parse_semver(ver)
        # Prefer explicit stable flag OR non-prerelease version, then highest semver
        stable_flag = 1 if ld.get("stable") else is_st_ver
        return (stable_flag, maj, min_, pat, is_st_ver)

    best = max(entries, key=sort_key)
    return str((best.get("loader") or best)["version"])


def _http_get_json(url: str, timeout: int = 18) -> Any:
    req = Request(
        url,
        headers={
            "User-Agent": "TL-Neo-Launcher/1.1",
            "Accept": "application/json",
        },
    )
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download_binary(url: str, dest: Path, timeout: int = 45) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) TL-Neo-Launcher/1.1",
            "Accept": "*/*",
        },
    )
    with urlopen(req, timeout=timeout) as resp, open(dest, "wb") as out:
        shutil.copyfileobj(resp, out)


def _fallback_forgecdn_urls(file_obj: dict[str, Any]) -> list[str]:
    urls: list[str] = []
    if file_obj.get("downloadUrl"):
        urls.append(str(file_obj["downloadUrl"]))
    fid = str(file_obj.get("id", ""))
    fname = str(file_obj.get("fileName", ""))
    if len(fid) >= 5 and fname:
        part1 = fid[:4]
        part2 = str(int(fid[4:]))
        urls.append(f"https://edge.forgecdn.net/files/{part1}/{part2}/{fname}")
        urls.append(f"https://mediafilez.forgecdn.net/files/{part1}/{part2}/{fname}")
    # Deduplicate preserving order
    seen: set[str] = set()
    unique: list[str] = []
    for u in urls:
        if u not in seen:
            seen.add(u)
            unique.append(u)
    return unique


def get_release_mc_versions(limit: int = 35) -> list[str]:
    try:
        manifest = _http_get_json(MOJANG_MANIFEST_URL, timeout=12)
        releases = [
            v["id"]
            for v in manifest.get("versions", [])
            if v.get("type") == "release"
        ]
        return releases[:limit]
    except Exception:
        return ["26.3", "1.21.4", "1.21.1", "1.21", "1.20.6", "1.20.4", "1.20.1", "1.19.2", "1.18.2", "1.16.5", "1.12.2"]


def search_curseforge_mods(
    query: str = "",
    mc_version: str = "",
    mod_loader: str = "",
    sort_field: int = 2,
    index: int = 0,
    page_size: int = 20,
    class_id: int = 6,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "gameId": 432,
        "classId": int(class_id or 6),
        "sortField": sort_field,
        "sortOrder": "desc",
        "index": index,
        "pageSize": page_size,
    }
    if query.strip():
        params["searchFilter"] = query.strip()
    if mc_version.strip():
        params["gameVersion"] = mc_version.strip()
    loader_id = LOADER_TO_CF_ID.get(mod_loader.lower().strip()) if int(class_id or 6) in (6, 4471) else None
    if loader_id:
        params["modLoaderType"] = loader_id

    url = f"{CF_API_BASE}/mods/search?{urlencode(params)}"
    raw = _http_get_json(url, timeout=18)

    mods: list[dict[str, Any]] = []
    for m in raw.get("data", []):
        loaders: list[str] = []
        versions: list[str] = []
        for idx_item in m.get("latestFilesIndexes", []):
            lid = idx_item.get("modLoader")
            lname = CF_ID_TO_LOADER.get(lid)
            if lname and lname not in loaders:
                loaders.append(lname)
            gv = idx_item.get("gameVersion")
            if gv and gv not in versions:
                versions.append(gv)

        mods.append(
            {
                "id": m["id"],
                "name": m.get("name", ""),
                "slug": m.get("slug", ""),
                "summary": m.get("summary", ""),
                "downloadCount": m.get("downloadCount", 0),
                "authors": ", ".join(a.get("name", "") for a in m.get("authors", [])[:2]),
                "logoUrl": (m.get("logo") or {}).get("thumbnailUrl") or (m.get("logo") or {}).get("url") or "",
                "loaders": loaders,
                "versions": versions[:6],
            }
        )

    return {
        "mods": mods,
        "pagination": raw.get("pagination", {}),
    }


def get_mod_files(
    mod_id: int,
    mc_version: str = "",
    mod_loader: str = "",
    page_size: int = 25,
    class_id: int = 6,
) -> list[dict[str, Any]]:
    params: dict[str, Any] = {"pageSize": page_size}
    if mc_version.strip():
        params["gameVersion"] = mc_version.strip()
    loader_id = LOADER_TO_CF_ID.get(mod_loader.lower().strip()) if int(class_id or 6) in (6, 4471) else None
    if loader_id:
        params["modLoaderType"] = loader_id

    url = f"{CF_API_BASE}/mods/{mod_id}/files?{urlencode(params)}"
    raw = _http_get_json(url, timeout=18)
    files = raw.get("data", [])

    # Fallback: if loader filter returned nothing (common for Quilt -> Fabric compatibility)
    if not files and int(class_id or 6) in (6, 4471) and mod_loader.lower().strip() == "quilt":
        params["modLoaderType"] = LOADER_TO_CF_ID["fabric"]
        raw = _http_get_json(f"{CF_API_BASE}/mods/{mod_id}/files?{urlencode(params)}", timeout=18)
        files = raw.get("data", [])

    # Secondary fallback without loader filter (or without version filter for shaders/resourcepacks)
    if not files and loader_id:
        params.pop("modLoaderType", None)
        raw = _http_get_json(f"{CF_API_BASE}/mods/{mod_id}/files?{urlencode(params)}", timeout=18)
        files = raw.get("data", [])

    if not files and params.get("gameVersion"):
        params.pop("gameVersion", None)
        raw = _http_get_json(f"{CF_API_BASE}/mods/{mod_id}/files?{urlencode(params)}", timeout=18)
        files = raw.get("data", [])

    return files


def ensure_vanilla_json(mc_dir: Path, mc_version: str) -> Path:
    ver_dir = mc_dir / "versions" / mc_version
    ver_json = ver_dir / f"{mc_version}.json"
    if ver_json.exists():
        return ver_json

    manifest = _http_get_json(MOJANG_MANIFEST_URL, timeout=15)
    entry = next((v for v in manifest.get("versions", []) if v.get("id") == mc_version), None)
    if not entry:
        raise ValueError(f"Версия Minecraft '{mc_version}' не найдена в манифесте Mojang.")

    data = _http_get_json(entry["url"], timeout=15)
    ver_dir.mkdir(parents=True, exist_ok=True)
    ver_json.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return ver_json


def _write_modpack_metadata(profile_dir: Path, profile_name: str, mc_version: str, loader: str) -> None:
    (profile_dir / "mods").mkdir(parents=True, exist_ok=True)
    ta_path = profile_dir / "TLauncherAdditional.json"
    if ta_path.exists():
        return
    ta_payload = {
        "activateSkinCapeForUserVersion": False,
        "skipHashsumValidation": False,
        "tlauncherVersion": 0,
        "source": "tl_neo_curseforge",
        "jar": mc_version,
        "skinVersion": False,
        "modpack": {
            "modpackMemory": False,
            "memory": 0,
            "name": profile_name,
            "favorite": False,
            "version": {
                "name": "1.0",
                "mods": [],
                "gameVersionDTO": {"name": mc_version},
                "minecraftVersionTypes": [{"name": loader.lower()}],
            },
        },
    }
    ta_path.write_text(json.dumps(ta_payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _find_any_java_exe(mc_dir: Path) -> str:
    rt = mc_dir / "runtime"
    if rt.exists():
        for pref in ("java-runtime-epsilon", "java-runtime-delta", "java-runtime-gamma"):
            d = rt / pref
            if d.exists():
                for cand in d.rglob("java.exe"):
                    return str(cand)
        for cand in rt.rglob("java.exe"):
            return str(cand)
    found = shutil.which("java")
    if found:
        return found
    raise FileNotFoundError("Не найдена Java для установки Forge/NeoForge.")


def create_modded_profile(
    mc_dir: Path,
    profile_name: str,
    mc_version: str,
    loader: str,
    on_progress: Optional[Callable[[str, int], None]] = None,
    loader_version: str = "",
) -> Path:
    def prog(msg: str, pct: int) -> None:
        if on_progress:
            on_progress(msg, pct)

    clean_name = re.sub(r'[<>:"/\\|?*]', "", profile_name).strip()
    if not clean_name:
        clean_name = f"{loader.capitalize()} {mc_version}"

    loader_l = loader.lower().strip()
    profile_dir = mc_dir / "versions" / clean_name
    profile_json = profile_dir / f"{clean_name}.json"

    if profile_json.exists():
        _write_modpack_metadata(profile_dir, clean_name, mc_version, loader_l)
        return profile_dir

    prog(f"Получение метаданных Minecraft {mc_version}...", 15)
    ensure_vanilla_json(mc_dir, mc_version)

    if loader_l == "fabric":
        prog(f"Загрузка профиля Fabric для {mc_version}...", 45)
        prof = None
        if loader_version:
            try:
                prof = _http_get_json(
                    f"{FABRIC_META_BASE}/versions/loader/{mc_version}/{loader_version}/profile/json",
                    timeout=15,
                )
            except Exception:
                prof = None
        if not prof:
            loaders = _http_get_json(f"{FABRIC_META_BASE}/versions/loader/{mc_version}", timeout=15)
            if not loaders:
                raise ValueError(f"Fabric не поддерживает Minecraft {mc_version}.")
            loader_ver = _pick_best_loader_version(loaders)
            prof = _http_get_json(
                f"{FABRIC_META_BASE}/versions/loader/{mc_version}/{loader_ver}/profile/json",
                timeout=15,
            )
        prof["id"] = clean_name
        profile_dir.mkdir(parents=True, exist_ok=True)
        profile_json.write_text(json.dumps(prof, indent=2, ensure_ascii=False), encoding="utf-8")

    elif loader_l == "quilt":
        prog(f"Загрузка профиля Quilt для {mc_version}...", 45)
        prof = None
        if loader_version:
            try:
                prof = _http_get_json(
                    f"{QUILT_META_BASE}/versions/loader/{mc_version}/{loader_version}/profile/json",
                    timeout=15,
                )
            except Exception:
                prof = None
        if not prof:
            loaders = _http_get_json(f"{QUILT_META_BASE}/versions/loader/{mc_version}", timeout=15)
            if not loaders:
                raise ValueError(f"Quilt не поддерживает Minecraft {mc_version}.")
            loader_ver = _pick_best_loader_version(loaders)
            prof = _http_get_json(
                f"{QUILT_META_BASE}/versions/loader/{mc_version}/{loader_ver}/profile/json",
                timeout=15,
            )
        prof["id"] = clean_name
        profile_dir.mkdir(parents=True, exist_ok=True)
        profile_json.write_text(json.dumps(prof, indent=2, ensure_ascii=False), encoding="utf-8")

    elif loader_l in ("neoforge", "forge"):
        java_exe = _find_any_java_exe(mc_dir)
        # Ensure launcher_profiles.json exists for Forge/NeoForge installer
        lp = mc_dir / "launcher_profiles.json"
        if not lp.exists():
            lp.write_text(json.dumps({"profiles": {}}, indent=2), encoding="utf-8")

        if loader_l == "neoforge":
            prog(f"Поиск NeoForge для {mc_version}...", 30)
            nf_data = _http_get_json(NEOFORGE_VERSIONS_URL, timeout=15)
            all_nf = nf_data.get("versions", [])
            if loader_version and loader_version in all_nf:
                nf_ver = loader_version
            else:
                # NeoForge version prefix: e.g. 1.21.1 -> 21.1., 1.20.4 -> 20.4., 26.3 -> 26.3.
                parts = mc_version.split(".")
                if mc_version.startswith("1.") and len(parts) >= 2:
                    prefix = f"{parts[1]}.{parts[2] if len(parts) > 2 else '0'}."
                else:
                    prefix = f"{mc_version}."
                candidates = [v for v in all_nf if v.startswith(prefix) and "beta" not in v and "alpha" not in v]
                if not candidates:
                    candidates = [v for v in all_nf if v.startswith(prefix)]
                if not candidates:
                    raise ValueError(f"NeoForge для Minecraft {mc_version} не найден.")
                nf_ver = candidates[-1]
            installer_url = f"{NEOFORGE_MAVEN_BASE}/{nf_ver}/neoforge-{nf_ver}-installer.jar"
            expected_id = f"neoforge-{nf_ver}"
        else:
            prog(f"Поиск Forge для {mc_version}...", 30)
            forge_ver = loader_version
            if not forge_ver:
                promos = _http_get_json(FORGE_PROMOS_URL, timeout=15).get("promos", {})
                forge_ver = promos.get(f"{mc_version}-recommended") or promos.get(f"{mc_version}-latest")
            if not forge_ver:
                raise ValueError(f"Forge для Minecraft {mc_version} не найден.")
            full_ver = f"{mc_version}-{forge_ver}"
            installer_url = f"{FORGE_MAVEN_BASE}/{full_ver}/forge-{full_ver}-installer.jar"
            expected_id = f"{mc_version}-forge-{forge_ver}"

        with tempfile.TemporaryDirectory() as tmp:
            inst_jar = Path(tmp) / "installer.jar"
            prog(f"Загрузка установщика {loader_l}...", 45)
            _download_binary(installer_url, inst_jar, timeout=60)

            prog(f"Установка {loader_l} (может занять ~20 сек)...", 65)
            proc = subprocess.run(
                [java_exe, "-jar", str(inst_jar), "--installClient", str(mc_dir)],
                capture_output=True,
                text=True,
                timeout=180,
                creationflags=0x08000000,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"Ошибка установщика {loader_l}: {proc.stderr or proc.stdout}")

        installed_dir = mc_dir / "versions" / expected_id
        installed_json = installed_dir / f"{expected_id}.json"
        if not installed_json.exists():
            # Find newest modified version dir matching loader
            cands = sorted(
                (mc_dir / "versions").iterdir(),
                key=lambda d: d.stat().st_mtime,
                reverse=True,
            )
            for c in cands:
                if c.is_dir() and loader_l in c.name.lower() and (c / f"{c.name}.json").exists():
                    installed_dir = c
                    installed_json = c / f"{c.name}.json"
                    break
        if not installed_json.exists():
            raise FileNotFoundError(f"Установщик {loader_l} завершился, но профиль не найден.")

        prof = json.loads(installed_json.read_text(encoding="utf-8"))
        prof["id"] = clean_name
        profile_dir.mkdir(parents=True, exist_ok=True)
        profile_json.write_text(json.dumps(prof, indent=2, ensure_ascii=False), encoding="utf-8")
        if installed_dir != profile_dir and (installed_dir / f"{installed_dir.name}.jar").exists():
            shutil.copy2(installed_dir / f"{installed_dir.name}.jar", profile_dir / f"{clean_name}.jar")
    else:
        raise ValueError(f"Неизвестный загрузчик модов: {loader}")

    prog("Настройка папки модов и профиля...", 90)
    _write_modpack_metadata(profile_dir, clean_name, mc_version, loader_l)
    prog(f"Версия {clean_name} готова!", 100)
    return profile_dir


MANIFEST_FILENAME = "tl_neo_manifest.json"


def _load_manifest(profile_dir: Path) -> dict[str, Any]:
    mf = profile_dir / MANIFEST_FILENAME
    if mf.exists():
        try:
            data = json.loads(mf.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("items"), dict):
                return data
        except Exception:
            pass
    return {"items": {}}


def _save_manifest(profile_dir: Path, data: dict[str, Any]) -> None:
    profile_dir.mkdir(parents=True, exist_ok=True)
    mf = profile_dir / MANIFEST_FILENAME
    mf.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _record_installed_item(
    profile_dir: Path,
    mod_id: int,
    file_id: int,
    file_name: str,
    folder: str,
    class_id: int,
) -> None:
    data = _load_manifest(profile_dir)
    data["items"][str(mod_id)] = {
        "modId": int(mod_id),
        "fileId": int(file_id or 0),
        "fileName": str(file_name),
        "folder": str(folder),
        "classId": int(class_id),
    }
    _save_manifest(profile_dir, data)


def _norm_token(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def get_installed_cf_items(mc_dir: Path, profile_name: str) -> dict[str, Any]:
    """Return persistent installed CurseForge IDs, file IDs, and scanned mod IDs verified on disk."""
    profile_dir = mc_dir / "versions" / profile_name
    if not profile_dir.exists():
        return {
            "cfIds": [],
            "cfFileIds": {},
            "modIds": [],
            "fileTokens": [],
            "items": [],
        }

    ta_path = profile_dir / "TLauncherAdditional.json"
    ta: dict[str, Any] = {}
    if ta_path.exists():
        try:
            ta = json.loads(ta_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    is_modpack = isinstance(ta.get("modpack"), dict)
    game_dir = profile_dir if is_modpack else mc_dir

    def file_exists_in_folder(folder: str, fname: str) -> bool:
        d = game_dir / folder
        if not d.exists() or not fname:
            return False
        if (d / fname).exists():
            return True
        if folder == "mods" and (d / (fname + ".disabled")).exists():
            return True
        return False

    # 1. Verify and prune tl_neo_manifest.json against disk
    manifest = _load_manifest(profile_dir)
    items_map: dict[str, dict[str, Any]] = {}
    dirty = False
    for k, entry in manifest.get("items", {}).items():
        if not isinstance(entry, dict):
            dirty = True
            continue
        folder = str(entry.get("folder") or "mods")
        fname = str(entry.get("fileName") or "")
        if file_exists_in_folder(folder, fname):
            items_map[k] = entry
        else:
            dirty = True
    if dirty:
        _save_manifest(profile_dir, {**manifest, "items": items_map})

    cf_ids: set[int] = set()
    cf_file_ids: dict[str, int] = {}
    for k, entry in items_map.items():
        mid = int(entry.get("modId") or k)
        cf_ids.add(mid)
        if entry.get("fileId"):
            cf_file_ids[str(mid)] = int(entry["fileId"])

    # 2. Also include TLauncherAdditional.json modpack entries that exist on disk
    mp_ver = (ta.get("modpack") or {}).get("version") or {}
    for list_key, folder in (("mods", "mods"), ("resourcePacks", "resourcepacks"), ("shaderpacks", "shaderpacks")):
        for entry in mp_ver.get(list_key, []) or []:
            if not isinstance(entry, dict) or not entry.get("id"):
                continue
            mid = int(entry["id"])
            meta = ((entry.get("version") or {}).get("metadata") or {})
            rel_path = str(meta.get("path") or "")
            fname = Path(rel_path).name if rel_path else ""
            fid = int((entry.get("version") or {}).get("id") or 0)
            if fname and file_exists_in_folder(folder, fname):
                cf_ids.add(mid)
                if fid and str(mid) not in cf_file_ids:
                    cf_file_ids[str(mid)] = fid

    # 3. Scan actual .jar/.zip files in game_dir for mod IDs & filename tokens
    mod_ids: set[str] = set()
    file_tokens: set[str] = set()
    mods_dir = game_dir / "mods"
    if mods_dir.exists():
        scan = scan_mods_requirements(mods_dir, mc_version=mc_version)
        for mid in scan["installedIds"].keys():
            mod_ids.add(mid)
            if mid in KNOWN_MOD_ID_TO_CF:
                cf_ids.add(KNOWN_MOD_ID_TO_CF[mid])
        for f in mods_dir.iterdir():
            if f.is_file() and f.name.endswith((".jar", ".jar.disabled")):
                base = f.name[:-13] if f.name.endswith(".jar.disabled") else f.name[:-4]
                file_tokens.add(_norm_token(base))

    for folder in ("resourcepacks", "shaderpacks"):
        d = game_dir / folder
        if d.exists():
            for f in d.iterdir():
                if not f.name.endswith(".txt"):
                    stem = f.stem if f.is_file() else f.name
                    file_tokens.add(_norm_token(stem))

    return {
        "cfIds": sorted(cf_ids),
        "cfFileIds": cf_file_ids,
        "modIds": sorted(mod_ids),
        "fileTokens": sorted(t for t in file_tokens if len(t) >= 4),
        "items": list(items_map.values()),
    }


def install_curseforge_mod(
    mc_dir: Path,
    profile_name: str,
    mod_id: int,
    file_id: Optional[int] = None,
    mc_version: str = "",
    mod_loader: str = "",
    auto_create: bool = True,
    on_progress: Optional[Callable[[str, int], None]] = None,
    class_id: int = 6,
) -> dict[str, Any]:
    def prog(msg: str, pct: int) -> None:
        if on_progress:
            on_progress(msg, pct)

    cid = int(class_id or 6)
    folder_name = CLASS_TO_FOLDER.get(cid, "mods")
    profile_dir = mc_dir / "versions" / profile_name
    profile_json = profile_dir / f"{profile_name}.json"

    if not profile_json.exists():
        if not auto_create:
            raise FileNotFoundError(f"Профиль '{profile_name}' не найден.")
        if not mc_version or not mod_loader or mod_loader == "any":
            raise ValueError("Для автоматического создания версии выберите версию Minecraft и загрузчик (например, Fabric).")
        create_modded_profile(mc_dir, profile_name, mc_version, mod_loader, on_progress=on_progress)

    ta_path = profile_dir / "TLauncherAdditional.json"
    ta: dict[str, Any] = {}
    if ta_path.exists():
        try:
            ta = json.loads(ta_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    is_modpack = isinstance(ta.get("modpack"), dict)
    if cid == 6 and not is_modpack:
        # Installing a mod into a non-isolated profile -> isolate it cleanly like a modpack
        _write_modpack_metadata(profile_dir, profile_name, mc_version or profile_name, mod_loader or "fabric")
        is_modpack = True

    game_dir = profile_dir if is_modpack else mc_dir
    target_dir = game_dir / folder_name
    target_dir.mkdir(parents=True, exist_ok=True)

    installed_files: list[str] = []
    visited_mods: set[int] = set()
    existing_manifest = _load_manifest(profile_dir)

    def install_recursive(cur_mod_id: int, cur_file_id: Optional[int], depth: int) -> None:
        if cur_mod_id in visited_mods or depth > 3:
            return
        visited_mods.add(cur_mod_id)

        # Skip redundant download when no specific file_id was requested and it's already on disk
        prev_entry = existing_manifest.get("items", {}).get(str(cur_mod_id))
        if not cur_file_id and isinstance(prev_entry, dict):
            prev_fname = str(prev_entry.get("fileName") or "")
            prev_folder = str(prev_entry.get("folder") or folder_name)
            if prev_fname and ((game_dir / prev_folder / prev_fname).exists() or (game_dir / prev_folder / (prev_fname + ".disabled")).exists()):
                installed_files.append(prev_fname)
                return

        target_file: Optional[dict[str, Any]] = None
        if cur_file_id:
            resp = _http_get_json(f"{CF_API_BASE}/mods/{cur_mod_id}/files/{cur_file_id}", timeout=15)
            target_file = resp.get("data")
        else:
            files = get_mod_files(cur_mod_id, mc_version=mc_version, mod_loader=mod_loader, page_size=25, class_id=cid)
            if not files:
                raise ValueError(f"Для #{cur_mod_id} не найдено совместимого файла под {mc_version} ({mod_loader or 'any'}).")
            # Prefer release (1), then beta (2), then alpha (3)
            files.sort(key=lambda f: (f.get("releaseType", 3), -f.get("id", 0)))
            target_file = files[0]

        if not target_file:
            return

        fname = target_file["fileName"]
        tf_id = int(target_file.get("id") or 0)
        dest = target_dir / fname

        # If switching to a different file version for the same mod, remove the previous jar/zip
        if cur_file_id and isinstance(prev_entry, dict):
            old_fname = str(prev_entry.get("fileName") or "")
            if old_fname and old_fname != fname:
                (target_dir / old_fname).unlink(missing_ok=True)
                (target_dir / (old_fname + ".disabled")).unlink(missing_ok=True)

        if not dest.exists():
            pct = 45 if depth == 0 else min(90, 55 + depth * 12)
            prog(f"Скачивание {fname}...", pct)
            downloaded = False
            last_err: Optional[Exception] = None
            for url in _fallback_forgecdn_urls(target_file):
                try:
                    _download_binary(url, dest, timeout=45)
                    with open(dest, "rb") as fh:
                        if fh.read(2) == b"PK":
                            downloaded = True
                            break
                    dest.unlink(missing_ok=True)
                except Exception as exc:
                    last_err = exc
                    dest.unlink(missing_ok=True)
            if not downloaded:
                raise RuntimeError(f"Не удалось скачать {fname}: {last_err}")

        _record_installed_item(profile_dir, cur_mod_id, tf_id, fname, folder_name, cid)
        installed_files.append(fname)

        # Install required dependencies (relationType == 3) for mods
        if cid == 6:
            for dep in target_file.get("dependencies", []):
                if dep.get("relationType") == 3 and dep.get("modId"):
                    dep_id = int(dep["modId"])
                    if dep_id not in visited_mods:
                        prog(f"Установка зависимости (#{dep_id})...", 75)
                        try:
                            install_recursive(dep_id, None, depth + 1)
                        except Exception:
                            pass

    prog(f"Поиск файла #{mod_id}...", 25)
    install_recursive(int(mod_id), file_id, 0)

    if cid == 6:
        prog("Проверка требований модов и версии загрузчика...", 92)
        fix_info = verify_and_fix_profile_requirements(
            mc_dir=mc_dir,
            profile_name=profile_name,
            on_log=lambda m: prog(m, 95),
            auto_download_deps=True,
        )
        for extra_f in fix_info.get("installedDeps", []):
            if extra_f not in installed_files:
                installed_files.append(extra_f)

    prog(f"Установлено: {', '.join(installed_files)}", 100)

    return {
        "ok": True,
        "profileName": profile_name,
        "installedFiles": installed_files,
        "folder": folder_name,
    }


def _inspect_zip_mod(
    zf: zipfile.ZipFile,
    is_root: bool,
    installed_ids: dict[str, str],
    all_depends: list[tuple[str, Any]],
    fabricloader_reqs: list[Any],
    quilt_loader_reqs: list[Any],
    depth: int = 0,
) -> None:
    if depth > 2:
        return
    names = set(zf.namelist())

    if "fabric.mod.json" in names:
        try:
            data = json.loads(zf.read("fabric.mod.json").decode("utf-8", errors="replace"))
            mid = str(data.get("id") or "").strip().lower()
            mver = str(data.get("version") or "0.0.0")
            if mid:
                installed_ids[mid] = mver
            for prov in data.get("provides", []) or []:
                pid = str(prov).strip().lower()
                if pid:
                    installed_ids.setdefault(pid, mver)
            if is_root:
                deps = data.get("depends") or {}
                if isinstance(deps, dict):
                    for dk, dv in deps.items():
                        dkl = str(dk).strip().lower()
                        if dkl == "fabricloader":
                            fabricloader_reqs.append(dv)
                        elif dkl in ("quilt_loader", "quilt-loader"):
                            quilt_loader_reqs.append(dv)
                        elif dkl not in BUILTIN_MOD_IDS:
                            all_depends.append((dkl, dv))
        except Exception:
            pass

    if "quilt.mod.json" in names:
        try:
            qraw = json.loads(zf.read("quilt.mod.json").decode("utf-8", errors="replace"))
            ql = qraw.get("quilt_loader") or {}
            mid = str(ql.get("id") or "").strip().lower()
            mver = str(ql.get("version") or "0.0.0")
            if mid:
                installed_ids[mid] = mver
            for prov in ql.get("provides", []) or []:
                pid = str(prov.get("id") if isinstance(prov, dict) else prov).strip().lower()
                pver = str(prov.get("version") if isinstance(prov, dict) else mver)
                if pid:
                    installed_ids.setdefault(pid, pver)
            if is_root:
                for dep in ql.get("depends", []) or []:
                    if isinstance(dep, str):
                        dl = dep.strip().lower()
                        if dl not in BUILTIN_MOD_IDS:
                            all_depends.append((dl, "*"))
                    elif isinstance(dep, dict) and not dep.get("optional"):
                        dl = str(dep.get("id") or "").strip().lower()
                        dv = dep.get("versions") or "*"
                        if dl == "fabricloader":
                            fabricloader_reqs.append(dv)
                        elif dl in ("quilt_loader", "quilt-loader"):
                            quilt_loader_reqs.append(dv)
                        elif dl and dl not in BUILTIN_MOD_IDS:
                            all_depends.append((dl, dv))
        except Exception:
            pass

    # Inspect bundled jars (e.g. META-INF/jars/*.jar) as installed providers
    for member in names:
        if member.startswith("META-INF/jars/") and member.endswith(".jar"):
            try:
                raw_nested = zf.read(member)
                with zipfile.ZipFile(io.BytesIO(raw_nested)) as nzf:
                    _inspect_zip_mod(nzf, False, installed_ids, all_depends, fabricloader_reqs, quilt_loader_reqs, depth + 1)
            except Exception:
                pass


def scan_mods_requirements(mods_dir: Path, mc_version: str = "") -> dict[str, Any]:
    installed_ids: dict[str, str] = {}
    all_depends: list[tuple[str, Any]] = []
    fabricloader_reqs: list[Any] = []
    quilt_loader_reqs: list[Any] = []
    mc_mismatches: list[tuple[str, str]] = []
    breaks_conflicts: list[tuple[str, str, Any]] = []
    all_breaks: list[tuple[str, dict[str, Any]]] = []

    if mods_dir.exists():
        for jar in mods_dir.iterdir():
            if jar.is_file() and jar.name.endswith(".jar"):
                try:
                    with zipfile.ZipFile(jar) as zf:
                        _inspect_zip_mod(zf, True, installed_ids, all_depends, fabricloader_reqs, quilt_loader_reqs)
                        names = set(zf.namelist())
                        if "fabric.mod.json" in names:
                            meta = json.loads(zf.read("fabric.mod.json").decode("utf-8", errors="ignore"))
                            mid = str(meta.get("id") or "").strip().lower()
                            deps = meta.get("depends") or {}
                            mc_req = deps.get("minecraft")
                            if mid and mc_version and mc_req and not _satisfies_constraint(mc_version, mc_req):
                                mc_mismatches.append((mid, str(mc_req)))
                            brks = meta.get("breaks") or {}
                            if mid and isinstance(brks, dict) and brks:
                                all_breaks.append((mid, brks))
                except Exception:
                    pass

    for mod_id, brks in all_breaks:
        for broken_id, constraint in brks.items():
            b_low = str(broken_id).strip().lower()
            inst_ver = installed_ids.get(b_low)
            if inst_ver and _satisfies_constraint(inst_ver, constraint):
                breaks_conflicts.append((mod_id, b_low, constraint))

    missing_deps: list[tuple[str, Any]] = []
    seen_missing: set[str] = set()
    for dep_id, constraint in all_depends:
        inst_ver = installed_ids.get(dep_id)
        if inst_ver is None or not _satisfies_constraint(inst_ver, constraint):
            if dep_id not in seen_missing:
                seen_missing.add(dep_id)
                missing_deps.append((dep_id, constraint))

    return {
        "installedIds": installed_ids,
        "fabricloaderReqs": fabricloader_reqs,
        "quiltLoaderReqs": quilt_loader_reqs,
        "missingDeps": missing_deps,
        "mcMismatches": mc_mismatches,
        "breaksConflicts": breaks_conflicts,
    }


def _get_quilt_fabric_shim_version(mc_dir: Path, quilt_ver: str) -> str:
    jar_path = mc_dir / "libraries" / "org" / "quiltmc" / "quilt-loader" / quilt_ver / f"quilt-loader-{quilt_ver}.jar"
    if not jar_path.exists():
        try:
            _download_binary(
                f"https://maven.quiltmc.org/repository/release/org/quiltmc/quilt-loader/{quilt_ver}/quilt-loader-{quilt_ver}.jar",
                jar_path,
                timeout=15,
            )
        except Exception:
            return ""
    try:
        with zipfile.ZipFile(jar_path) as zf:
            if "quilt.mod.json" in zf.namelist():
                q = json.loads(zf.read("quilt.mod.json").decode("utf-8", errors="replace"))
                for prov in (q.get("quilt_loader") or {}).get("provides", []) or []:
                    if isinstance(prov, dict) and prov.get("id") == "fabricloader":
                        return str(prov.get("version") or "")
    except Exception:
        pass
    return ""


def _resolve_cf_id_for_mod_slug(mod_id_str: str, mc_version: str, loader: str) -> Optional[int]:
    key = mod_id_str.strip().lower()
    if key in KNOWN_MOD_ID_TO_CF:
        return KNOWN_MOD_ID_TO_CF[key]
    try:
        search_res = search_curseforge_mods(
            query=key.replace("-", " ").replace("_", " "),
            mc_version=mc_version,
            mod_loader=loader,
            sort_field=2,
            page_size=6,
            class_id=6,
        )
        for m in search_res.get("mods", []):
            slug = str(m.get("slug") or "").lower()
            if slug == key or slug.replace("-", "") == key.replace("-", "").replace("_", ""):
                return int(m["id"])
    except Exception:
        pass
    return None


def verify_and_fix_profile_requirements(
    mc_dir: Path,
    profile_name: str,
    on_log: Optional[Callable[[str], None]] = None,
    auto_download_deps: bool = True,
) -> dict[str, Any]:
    def log(msg: str) -> None:
        if on_log:
            on_log(msg)

    profile_dir = mc_dir / "versions" / profile_name
    profile_json = profile_dir / f"{profile_name}.json"
    if not profile_json.exists():
        return {"upgradedLoader": False, "installedDeps": []}

    try:
        vjson = json.loads(profile_json.read_text(encoding="utf-8"))
    except Exception:
        return {"upgradedLoader": False, "installedDeps": []}

    ta_path = profile_dir / "TLauncherAdditional.json"
    ta: dict[str, Any] = {}
    if ta_path.exists():
        try:
            ta = json.loads(ta_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    main_class = vjson.get("mainClass", "")
    loader = ""
    if "fabricmc" in main_class:
        loader = "fabric"
    elif "quiltmc" in main_class:
        loader = "quilt"
    else:
        return {"upgradedLoader": False, "installedDeps": []}

    mc_version = (
        ((ta.get("modpack") or {}).get("version") or {}).get("gameVersionDTO", {}).get("name")
        or ta.get("jar")
        or vjson.get("jar")
        or vjson.get("inheritsFrom")
        or ""
    )
    if not mc_version:
        return {"upgradedLoader": False, "installedDeps": []}

    is_modpack = isinstance(ta.get("modpack"), dict)
    mods_dir = (profile_dir / "mods") if is_modpack else (mc_dir / "mods")
    if not mods_dir.exists():
        return {"upgradedLoader": False, "installedDeps": []}

    scan = scan_mods_requirements(mods_dir, mc_version=mc_version)
    upgraded_loader = False

    # 1. Verify & auto-upgrade Fabric/Quilt loader version if mods require newer
    cur_loader_ver = ""
    for lib in vjson.get("libraries", []):
        name = str(lib.get("name") or "")
        if loader == "fabric" and name.startswith("net.fabricmc:fabric-loader:"):
            cur_loader_ver = name.split(":", 2)[2]
            break
        if loader == "quilt" and name.startswith("org.quiltmc:quilt-loader:"):
            cur_loader_ver = name.split(":", 2)[2]
            break

    if loader == "fabric" and cur_loader_ver:
        needs_upgrade = any(
            not _satisfies_constraint(cur_loader_ver, req)
            for req in scan["fabricloaderReqs"]
        )
        if needs_upgrade:
            try:
                loaders = _http_get_json(f"{FABRIC_META_BASE}/versions/loader/{mc_version}", timeout=15)
                best_ver = _pick_best_loader_version(loaders)
                if _cmp_semver(best_ver, cur_loader_ver) > 0:
                    log(f"[NeoLauncher] Обновление Fabric Loader: {cur_loader_ver} → {best_ver} (требование модов)...")
                    new_prof = _http_get_json(
                        f"{FABRIC_META_BASE}/versions/loader/{mc_version}/{best_ver}/profile/json",
                        timeout=15,
                    )
                    new_prof["id"] = profile_name
                    profile_json.write_text(json.dumps(new_prof, indent=2, ensure_ascii=False), encoding="utf-8")
                    upgraded_loader = True
            except Exception as exc:
                log(f"[NeoLauncher][WARN] Не удалось обновить Fabric Loader: {exc}")

    elif loader == "quilt" and cur_loader_ver:
        quilt_unsatisfied = any(
            not _satisfies_constraint(cur_loader_ver, req)
            for req in scan["quiltLoaderReqs"]
        )
        shim_ver = _get_quilt_fabric_shim_version(mc_dir, cur_loader_ver)
        fabric_unsatisfied = False
        if scan["fabricloaderReqs"]:
            if not shim_ver:
                fabric_unsatisfied = True
            else:
                fabric_unsatisfied = any(
                    not _satisfies_constraint(shim_ver, req)
                    for req in scan["fabricloaderReqs"]
                )
        # Also upgrade old beta quilt-loader if any requirement check triggered
        if quilt_unsatisfied or fabric_unsatisfied:
            try:
                loaders = _http_get_json(f"{QUILT_META_BASE}/versions/loader/{mc_version}", timeout=15)
                best_ver = _pick_best_loader_version(loaders)
                if best_ver != cur_loader_ver:
                    log(
                        f"[NeoLauncher] Обновление Quilt Loader: {cur_loader_ver} (fabricloader {shim_ver or '?'}) → {best_ver}..."
                    )
                    new_prof = _http_get_json(
                        f"{QUILT_META_BASE}/versions/loader/{mc_version}/{best_ver}/profile/json",
                        timeout=15,
                    )
                    new_prof["id"] = profile_name
                    profile_json.write_text(json.dumps(new_prof, indent=2, ensure_ascii=False), encoding="utf-8")
                    upgraded_loader = True
            except Exception as exc:
                log(f"[NeoLauncher][WARN] Не удалось обновить Quilt Loader: {exc}")

    # 2. Verify & auto-install missing or incompatible mod dependencies declared in fabric.mod.json / quilt.mod.json
    def _remove_old_jars_for_mod_id(target_mod_id: str, keep_filename: str) -> list[str]:
        removed: list[str] = []
        norm_target = target_mod_id.lower()
        for jar in list(mods_dir.iterdir()):
            if not (jar.is_file() and jar.name.endswith(".jar")) or jar.name == keep_filename:
                continue
            try:
                with zipfile.ZipFile(jar) as zf:
                    names = set(zf.namelist())
                    found_id = ""
                    if "fabric.mod.json" in names:
                        meta = json.loads(zf.read("fabric.mod.json").decode("utf-8", errors="ignore"))
                        found_id = str(meta.get("id") or "").lower()
                    elif "quilt.mod.json" in names:
                        meta = json.loads(zf.read("quilt.mod.json").decode("utf-8", errors="ignore"))
                        found_id = str((meta.get("quilt_loader") or {}).get("id") or "").lower()
                    if found_id == norm_target:
                        jar.unlink(missing_ok=True)
                        removed.append(jar.name)
            except Exception:
                pass
        return removed

    def _try_modrinth_dep(dep_id: str, constraint: Any) -> Optional[str]:
        try:
            from modrinth_service import _download_file as _mr_download, get_modrinth_versions

            loaders_to_try = [loader]
            if loader == "quilt":
                loaders_to_try.append("fabric")
            # Always match the profile's exact Minecraft version first so we never install e.g. 26.1.2-only jars on 26.1
            mc_candidates = [mc_version]

            for mc_cand in mc_candidates:
                for ldr in loaders_to_try:
                    versions = get_modrinth_versions(dep_id, mc_cand, ldr, "mod")
                    for v in versions:
                        vnum = str(v.get("versionNumber") or "")
                        fname = v.get("fileName") or ""
                        # Skip builds explicitly tagged for a different patch version (e.g. +mc26.1.2 on 26.1)
                        m_mc_tag = re.search(r"\+mc(\d+\.\d+(?:\.\d+)?)", fname)
                        if m_mc_tag and m_mc_tag.group(1) != mc_version:
                            continue
                        # Extract clean semver prefix from strings like "mc26.1-0.8.7-fabric"
                        m_sv = re.search(r"(\d+\.\d+(?:\.\d+)?)", vnum.replace(f"mc{mc_cand}", ""))
                        clean_ver = m_sv.group(1) if m_sv else vnum
                        if constraint and constraint != "*" and not _satisfies_constraint(clean_ver, constraint):
                            continue
                        dl_url = v.get("downloadUrl") or ""
                        if not fname or not dl_url:
                            continue
                        dest = mods_dir / fname
                        if dest.exists():
                            return fname
                        _mr_download(dl_url, dest, timeout=45)
                        if dest.exists():
                            with open(dest, "rb") as fh:
                                if fh.read(2) == b"PK":
                                    return fname
                            dest.unlink(missing_ok=True)
        except Exception:
            pass
        return None

    installed_deps: list[str] = []
    if auto_download_deps and scan["missingDeps"]:
        for dep_id, constraint in scan["missingDeps"]:
            # On Quilt, quilted_fabric_api provides fabric-api
            if dep_id == "fabric-api" and loader == "quilt" and "quilted_fabric_api" in scan["installedIds"]:
                continue
            was_present = dep_id in scan["installedIds"]
            action_label = "Обновление несовместимой зависимости" if was_present else "Докачка обязательной зависимости"

            # Prefer Modrinth when matching exact version constraint (better semver + patch coverage)
            mr_fname = _try_modrinth_dep(dep_id, constraint)
            if mr_fname:
                removed_old = _remove_old_jars_for_mod_id(dep_id, mr_fname) if was_present else []
                extra = f" (заменено: {', '.join(removed_old)})" if removed_old else ""
                log(f"[NeoLauncher] {action_label} {dep_id} ({constraint}) → {mr_fname}{extra}")
                installed_deps.append(mr_fname)
                continue

            cf_id = _resolve_cf_id_for_mod_slug(dep_id, mc_version, loader)
            if not cf_id:
                continue
            try:
                files = get_mod_files(cf_id, mc_version=mc_version, mod_loader=loader, page_size=25, class_id=6)
                if not files:
                    continue
                files.sort(key=lambda f: (f.get("releaseType", 3), -f.get("id", 0)))
                chosen_file = None
                for cand in files:
                    if not constraint or constraint == "*":
                        chosen_file = cand
                        break
                    m_sv = re.search(r"(\d+\.\d+(?:\.\d+)?)", str(cand.get("fileName") or "").replace(mc_version, ""))
                    if m_sv and _satisfies_constraint(m_sv.group(1), constraint):
                        chosen_file = cand
                        break
                if chosen_file is None:
                    chosen_file = files[0]
                fname = chosen_file["fileName"]
                dest = mods_dir / fname
                if not dest.exists():
                    log(f"[NeoLauncher] {action_label} {dep_id} ({constraint}) → {fname}")
                    for url in _fallback_forgecdn_urls(chosen_file):
                        try:
                            _download_binary(url, dest, timeout=45)
                            with open(dest, "rb") as fh:
                                if fh.read(2) == b"PK":
                                    if was_present:
                                        _remove_old_jars_for_mod_id(dep_id, fname)
                                    _record_installed_item(
                                        profile_dir,
                                        cf_id,
                                        int(chosen_file.get("id") or 0),
                                        fname,
                                        "mods",
                                        6,
                                    )
                                    installed_deps.append(fname)
                                    break
                            dest.unlink(missing_ok=True)
                        except Exception:
                            dest.unlink(missing_ok=True)
            except Exception:
                pass

    # 3. Auto-replace mods built for the wrong Minecraft patch version (e.g. 26.1.2 jar on 26.1) or causing breaks conflicts
    if auto_download_deps and (scan.get("mcMismatches") or scan.get("breaksConflicts")):
        to_fix: dict[str, str] = {}
        for mid, req in scan.get("mcMismatches", []):
            to_fix[mid] = f"требует MC {req}, профиль {mc_version}"
        for mid, broken_id, _c in scan.get("breaksConflicts", []):
            to_fix.setdefault(mid, f"конфликт breaks с {broken_id}")
            to_fix.setdefault(broken_id, f"конфликт breaks с {mid}")
        for mid, reason in to_fix.items():
            mr_fname = _try_modrinth_dep(mid, "*")
            if mr_fname:
                removed_old = _remove_old_jars_for_mod_id(mid, mr_fname)
                extra = f" (заменено: {', '.join(removed_old)})" if removed_old else ""
                log(f"[NeoLauncher] Автозамена {mid} ({reason}) → {mr_fname}{extra}")
                installed_deps.append(mr_fname)

    return {"upgradedLoader": upgraded_loader, "installedDeps": installed_deps}


def update_version_profile(
    mc_dir: Path,
    version_id: str,
    new_name: str,
    isolated: bool,
    new_loader: str,
    mc_version: str,
    custom_ram_mb: int = 0,
    on_progress: Optional[Callable[[str, int], None]] = None,
) -> dict[str, Any]:
    def prog(msg: str, pct: int) -> None:
        if on_progress:
            on_progress(msg, pct)

    old_dir = mc_dir / "versions" / version_id
    if not old_dir.exists():
        raise FileNotFoundError(f"Версия '{version_id}' не найдена.")

    clean_new = re.sub(r'[<>:"/\\|?*]', "", new_name).strip() or version_id
    target_dir = old_dir

    # 1. Rename if requested
    if clean_new != version_id:
        new_dir = mc_dir / "versions" / clean_new
        if new_dir.exists():
            raise FileExistsError(f"Версия с именем '{clean_new}' уже существует.")
        prog(f"Переименование {version_id} → {clean_new}...", 15)
        old_dir.rename(new_dir)
        old_json = new_dir / f"{version_id}.json"
        if old_json.exists():
            old_json.rename(new_dir / f"{clean_new}.json")
        old_jar = new_dir / f"{version_id}.jar"
        if old_jar.exists():
            old_jar.rename(new_dir / f"{clean_new}.jar")
        target_dir = new_dir

    json_path = target_dir / f"{clean_new}.json"
    if json_path.exists():
        try:
            vj = json.loads(json_path.read_text(encoding="utf-8"))
            vj["id"] = clean_new
            json_path.write_text(json.dumps(vj, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    # 2. Switch/attach modloader if requested and different from current
    cur_vj = json.loads(json_path.read_text(encoding="utf-8")) if json_path.exists() else {}
    cur_mc = cur_vj.get("mainClass", "")
    cur_loader = "vanilla"
    if "quiltmc" in cur_mc:
        cur_loader = "quilt"
    elif "fabricmc" in cur_mc:
        cur_loader = "fabric"
    elif "cpw.mods" in cur_mc or "minecraftforge" in cur_mc or "neoforged" in cur_mc:
        cur_loader = "neoforge" if "neoforge" in clean_new.lower() else "forge"
    elif "launchwrapper" in cur_mc:
        cur_loader = "optifine"

    req_loader = (new_loader or "").lower().strip()
    if req_loader in ("fabric", "quilt", "neoforge", "forge") and req_loader != cur_loader:
        prog(f"Установка загрузчика {req_loader} для {mc_version}...", 40)
        # Preserve existing json backup and regenerate loader json
        if json_path.exists():
            json_path.unlink()
        create_modded_profile(mc_dir, clean_new, mc_version, req_loader, on_progress=on_progress)
    elif req_loader == "vanilla" and cur_loader != "vanilla":
        prog(f"Переключение на Vanilla {mc_version}...", 40)
        ensure_vanilla_json(mc_dir, mc_version)
        vanilla_json = mc_dir / "versions" / mc_version / f"{mc_version}.json"
        if vanilla_json.exists():
            vj = json.loads(vanilla_json.read_text(encoding="utf-8"))
            vj["id"] = clean_new
            json_path.write_text(json.dumps(vj, indent=2, ensure_ascii=False), encoding="utf-8")

    # 3. Update TLauncherAdditional.json (isolation & per-version RAM)
    ta_path = target_dir / "TLauncherAdditional.json"
    ta: dict[str, Any] = {}
    if ta_path.exists():
        try:
            ta = json.loads(ta_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    if isolated:
        (target_dir / "mods").mkdir(parents=True, exist_ok=True)
        (target_dir / "resourcepacks").mkdir(parents=True, exist_ok=True)
        (target_dir / "shaderpacks").mkdir(parents=True, exist_ok=True)
        if not isinstance(ta.get("modpack"), dict):
            ta["modpack"] = {
                "modpackMemory": False,
                "memory": 0,
                "name": clean_new,
                "favorite": False,
                "version": {
                    "name": "1.0",
                    "mods": [],
                    "gameVersionDTO": {"name": mc_version},
                    "minecraftVersionTypes": [{"name": req_loader or cur_loader}],
                },
            }
        else:
            ta["modpack"]["name"] = clean_new
            if isinstance(ta["modpack"].get("version"), dict):
                ta["modpack"]["version"]["gameVersionDTO"] = {"name": mc_version}
                ta["modpack"]["version"]["minecraftVersionTypes"] = [{"name": req_loader or cur_loader}]

        if custom_ram_mb > 0:
            ta["modpack"]["modpackMemory"] = True
            ta["modpack"]["memory"] = int(custom_ram_mb)
        else:
            ta["modpack"]["modpackMemory"] = False
            ta["modpack"]["memory"] = 0
        ta.setdefault("jar", mc_version)
        ta.setdefault("source", "tl_neo_curseforge")
        ta_path.write_text(json.dumps(ta, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        if "modpack" in ta:
            ta.pop("modpack", None)
            ta_path.write_text(json.dumps(ta, indent=2, ensure_ascii=False), encoding="utf-8")

    prog(f"Версия «{clean_new}» обновлена!", 100)
    return {"ok": True, "profileName": clean_new}


def delete_version_profile(mc_dir: Path, version_id: str) -> dict[str, Any]:
    target = mc_dir / "versions" / version_id
    if not target.exists():
        return {"ok": False, "error": "Папка версии не найдена"}
    shutil.rmtree(target)
    return {"ok": True}


def get_installed_modpacks(mc_dir: Path) -> dict[str, Any]:
    """Scan installed profiles for recorded CurseForge modpacks."""
    by_mod_id: dict[str, dict[str, Any]] = {}
    versions_dir = mc_dir / "versions"
    if not versions_dir.exists():
        return {"byModId": by_mod_id}

    for p_dir in versions_dir.iterdir():
        if not p_dir.is_dir() or not (p_dir / f"{p_dir.name}.json").exists():
            continue
        mf = _load_manifest(p_dir)
        mp = mf.get("cfModpack")
        if isinstance(mp, dict) and mp.get("modId"):
            by_mod_id[str(int(mp["modId"]))] = {
                "modId": int(mp["modId"]),
                "fileId": int(mp.get("fileId") or 0),
                "profileName": p_dir.name,
                "name": str(mp.get("name") or p_dir.name),
                "version": str(mp.get("version") or ""),
                "mcVersion": str(mp.get("mcVersion") or ""),
                "loader": str(mp.get("loader") or ""),
            }
    return {"byModId": by_mod_id}


def _parse_manifest_loader(mod_loaders: list[dict[str, Any]]) -> tuple[str, str]:
    chosen = None
    for entry in mod_loaders:
        if isinstance(entry, dict) and entry.get("primary"):
            chosen = str(entry.get("id") or "")
            break
    if not chosen and mod_loaders:
        first = mod_loaders[0]
        if isinstance(first, dict):
            chosen = str(first.get("id") or "")
    raw = chosen.strip()
    if "-" in raw:
        name, ver = raw.split("-", 1)
        name_l = name.lower().strip()
        if name_l in ("forge", "fabric", "neoforge", "quilt"):
            return name_l, ver.strip()
    for candidate in ("neoforge", "forge", "fabric", "quilt"):
        if candidate in raw.lower():
            return candidate, ""
    return "forge", ""


def _download_from_cf_file(file_obj: dict[str, Any], dest: Path, timeout: int = 45) -> None:
    last_err: Optional[Exception] = None
    for url in _fallback_forgecdn_urls(file_obj):
        try:
            _download_binary(url, dest, timeout=timeout)
            with open(dest, "rb") as fh:
                if fh.read(2) == b"PK":
                    return
            dest.unlink(missing_ok=True)
        except Exception as exc:
            last_err = exc
            dest.unlink(missing_ok=True)
    raise RuntimeError(f"Не удалось скачать {dest.name}: {last_err}")


def install_curseforge_modpack(
    mc_dir: Path,
    mod_id: int,
    file_id: Optional[int] = None,
    profile_name: str = "",
    mc_version: str = "",
    mod_loader: str = "",
    on_progress: Optional[Callable[[str, int], None]] = None,
) -> dict[str, Any]:
    """Download a CurseForge modpack zip, provision its loader, download all manifest mods, and extract overrides."""
    def prog(msg: str, pct: int) -> None:
        if on_progress:
            on_progress(msg, pct)

    mod_id_i = int(mod_id)
    prog(f"Получение информации о модпаке #{mod_id_i}...", 5)
    mod_info: dict[str, Any] = {}
    try:
        mod_info = _http_get_json(f"{CF_API_BASE}/mods/{mod_id_i}", timeout=15).get("data") or {}
    except Exception:
        mod_info = {}

    target_file: Optional[dict[str, Any]] = None
    if file_id and int(file_id) > 0:
        target_file = _http_get_json(f"{CF_API_BASE}/mods/{mod_id_i}/files/{int(file_id)}", timeout=15).get("data")
    else:
        files = get_mod_files(mod_id_i, mc_version=mc_version, mod_loader=mod_loader, page_size=25, class_id=4471)
        if not files:
            raise ValueError(f"Для модпака #{mod_id_i} не найдено подходящей сборки.")
        files.sort(key=lambda f: (f.get("releaseType", 3), -f.get("id", 0)))
        target_file = files[0]

    if not target_file:
        raise ValueError("Файл модпака не найден на CurseForge.")

    tf_id = int(target_file.get("id") or 0)
    pack_zip_name = str(target_file.get("fileName") or f"modpack-{mod_id_i}.zip")

    with tempfile.TemporaryDirectory(prefix="neo_pack_") as tmp_str:
        tmp_dir = Path(tmp_str)
        pack_zip = tmp_dir / pack_zip_name
        prog(f"Загрузка архива модпака {pack_zip_name}...", 14)
        _download_from_cf_file(target_file, pack_zip, timeout=90)

        with zipfile.ZipFile(pack_zip, "r") as zf:
            if "manifest.json" not in zf.namelist():
                raise ValueError("В архиве модпака отсутствует manifest.json (неподдерживаемый формат).")
            cf_mf = json.loads(zf.read("manifest.json").decode("utf-8"))

            mc_block = cf_mf.get("minecraft") or {}
            pack_mc_ver = str(mc_block.get("version") or mc_version or "").strip()
            if not pack_mc_ver:
                raise ValueError("В manifest.json модпака не указана версия Minecraft.")

            pack_loader, pack_loader_ver = _parse_manifest_loader(mc_block.get("modLoaders") or [])
            raw_title = profile_name.strip() or str(cf_mf.get("name") or mod_info.get("name") or f"Modpack {mod_id_i}")
            clean_name = re.sub(r'[<>:"/\\|?*]', "", raw_title).strip() or f"Modpack {mod_id_i}"

            # Reuse same-modpack profile if updating/reinstalling; disambiguate if another unrelated profile shares the name
            candidate_dir = mc_dir / "versions" / clean_name
            if (candidate_dir / f"{clean_name}.json").exists():
                existing_mf = _load_manifest(candidate_dir)
                existing_mp = existing_mf.get("cfModpack")
                if isinstance(existing_mp, dict) and int(existing_mp.get("modId") or 0) != mod_id_i:
                    clean_name = f"{clean_name} ({pack_mc_ver})"

            prog(f"Создание профиля {clean_name} ({pack_loader} {pack_mc_ver})...", 22)
            profile_dir = create_modded_profile(
                mc_dir=mc_dir,
                profile_name=clean_name,
                mc_version=pack_mc_ver,
                loader=pack_loader,
                loader_version=pack_loader_ver,
                on_progress=lambda m, p: prog(m, 22 + int(p * 0.18)),
            )

            files_list = [f for f in (cf_mf.get("files") or []) if isinstance(f, dict) and f.get("projectID") and f.get("fileID")]
            total_files = len(files_list)
            manifest_data = _load_manifest(profile_dir)
            items_map = manifest_data.setdefault("items", {})
            lock = threading.Lock()
            completed = 0
            downloaded_count = 0
            skipped_files: list[str] = []

            if total_files > 0:
                prog(f"Установка модов модпака (0/{total_files})...", 42)

                def fetch_one(entry: dict[str, Any]) -> None:
                    nonlocal completed, downloaded_count
                    pid = int(entry["projectID"])
                    fid = int(entry["fileID"])
                    required = bool(entry.get("required", True))
                    try:
                        f_resp = _http_get_json(f"{CF_API_BASE}/mods/{pid}/files/{fid}", timeout=18)
                        f_obj = f_resp.get("data")
                        if not isinstance(f_obj, dict) or not f_obj.get("fileName"):
                            raise ValueError(f"Файл #{fid} мода #{pid} не найден")
                        fname = str(f_obj["fileName"])
                        folder = "mods"
                        cid = 6
                        if not fname.lower().endswith(".jar"):
                            try:
                                m_meta = _http_get_json(f"{CF_API_BASE}/mods/{pid}", timeout=12).get("data") or {}
                                cid = int(m_meta.get("classId") or 12)
                                folder = CLASS_TO_FOLDER.get(cid, "resourcepacks")
                            except Exception:
                                cid = 6552 if "shader" in fname.lower() else 12
                                folder = CLASS_TO_FOLDER.get(cid, "resourcepacks")
                        dest_dir = profile_dir / folder
                        dest_dir.mkdir(parents=True, exist_ok=True)
                        dest = dest_dir / fname
                        if not dest.exists() and not (dest_dir / (fname + ".disabled")).exists():
                            _download_from_cf_file(f_obj, dest, timeout=45)
                        with lock:
                            items_map[str(pid)] = {
                                "modId": pid,
                                "fileId": fid,
                                "fileName": fname,
                                "folder": folder,
                                "classId": cid,
                            }
                            downloaded_count += 1
                    except Exception as exc:
                        with lock:
                            skipped_files.append(f"#{pid}/{fid}: {exc}" if required else f"#{pid}/{fid}")
                    finally:
                        with lock:
                            completed += 1
                            pct = 42 + int((completed / max(1, total_files)) * 45)
                            if completed == total_files or completed % 3 == 0:
                                prog(f"Загрузка модов модпака ({completed}/{total_files})...", pct)

                with ThreadPoolExecutor(max_workers=6) as pool:
                    futures = [pool.submit(fetch_one, entry) for entry in files_list]
                    for fut in as_completed(futures):
                        fut.result()

            if total_files > 0 and downloaded_count == 0:
                raise RuntimeError("Не удалось скачать ни одного мода из модпака.")

            overrides_dir_name = str(cf_mf.get("overrides") or "overrides").strip("/\\")
            if overrides_dir_name:
                prog("Копирование конфигов и ресурсов (overrides)...", 90)
                prefix = overrides_dir_name + "/"
                resolved_profile = profile_dir.resolve()
                for zinfo in zf.infolist():
                    if zinfo.is_dir() or not zinfo.filename.startswith(prefix):
                        continue
                    rel = zinfo.filename[len(prefix):].lstrip("/\\")
                    if not rel:
                        continue
                    target_path = (profile_dir / rel).resolve()
                    if not str(target_path).startswith(str(resolved_profile)):
                        continue
                    target_path.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(zinfo, "r") as src, open(target_path, "wb") as dst:
                        shutil.copyfileobj(src, dst)

            prog("Проверка совместимости загрузчика и зависимостей...", 95)
            verify_and_fix_profile_requirements(
                mc_dir=mc_dir,
                profile_name=clean_name,
                on_log=lambda m: prog(m, 97),
                auto_download_deps=False,
            )

            manifest_data["cfModpack"] = {
                "modId": mod_id_i,
                "fileId": tf_id,
                "name": str(cf_mf.get("name") or mod_info.get("name") or clean_name),
                "version": str(cf_mf.get("version") or target_file.get("displayName") or ""),
                "mcVersion": pack_mc_ver,
                "loader": pack_loader,
            }
            _save_manifest(profile_dir, manifest_data)

    prog(f"Модпак «{clean_name}» установлен ({downloaded_count} файлов)!", 100)
    return {
        "ok": True,
        "profileName": clean_name,
        "modpackId": mod_id_i,
        "modpackName": manifest_data["cfModpack"]["name"],
        "fileId": tf_id,
        "mcVersion": pack_mc_ver,
        "loader": pack_loader,
        "installedCount": downloaded_count,
        "totalCount": total_files,
        "skippedCount": len(skipped_files),
    }
