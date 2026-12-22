from __future__ import annotations

import gzip
import hashlib
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import threading
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.request import Request, urlopen


APP_DIR_NAME = ".tl-neo"


def default_minecraft_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / ".minecraft"
    return Path.home() / ".minecraft"


def default_tlauncher_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / ".tlauncher"
    return Path.home() / ".tlauncher"


def default_app_config_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / APP_DIR_NAME
    return Path.home() / APP_DIR_NAME


def offline_uuid(username: str) -> str:
    """Compute Minecraft-compatible offline player UUID (v3 MD5)."""
    raw = hashlib.md5(f"OfflinePlayer:{username}".encode("utf-8")).digest()
    b = bytearray(raw)
    b[6] = (b[6] & 0x0F) | 0x30
    b[8] = (b[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(b)).hex


def get_system_ram_mb() -> int:
    try:
        if platform.system() == "Windows":
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return int(stat.ullTotalPhys // (1024 * 1024))
    except Exception:
        pass
    return 16384


def parse_properties(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    if not path.exists():
        return result
    try:
        for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or line.startswith("!"):
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                v = v.replace("\\\\", "\\").replace("\\:", ":")
                result[k.strip()] = v.strip()
    except Exception:
        pass
    return result


def parse_nbt_servers(dat_path: Path) -> list[dict[str, Any]]:
    """Minimal pure-Python NBT parser for Minecraft servers.dat."""
    if not dat_path.exists():
        return []
    try:
        raw = dat_path.read_bytes()
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
    except Exception:
        return []

    pos = 0

    def read_bytes(n: int) -> bytes:
        nonlocal pos
        chunk = raw[pos : pos + n]
        pos += n
        return chunk

    def read_str() -> str:
        length = struct.unpack(">H", read_bytes(2))[0]
        return read_bytes(length).decode("utf-8", errors="replace")

    def read_payload(tag_id: int) -> Any:
        nonlocal pos
        if tag_id == 0:
            return None
        if tag_id == 1:
            return struct.unpack(">b", read_bytes(1))[0]
        if tag_id == 2:
            return struct.unpack(">h", read_bytes(2))[0]
        if tag_id == 3:
            return struct.unpack(">i", read_bytes(4))[0]
        if tag_id == 4:
            return struct.unpack(">q", read_bytes(8))[0]
        if tag_id == 5:
            return struct.unpack(">f", read_bytes(4))[0]
        if tag_id == 6:
            return struct.unpack(">d", read_bytes(8))[0]
        if tag_id == 7:
            n = struct.unpack(">i", read_bytes(4))[0]
            pos += n
            return f"<byte[{n}]>"
        if tag_id == 8:
            return read_str()
        if tag_id == 9:
            elem_type = struct.unpack(">B", read_bytes(1))[0]
            count = struct.unpack(">i", read_bytes(4))[0]
            return [read_payload(elem_type) for _ in range(count)]
        if tag_id == 10:
            obj: dict[str, Any] = {}
            while pos < len(raw):
                t = struct.unpack(">B", read_bytes(1))[0]
                if t == 0:
                    break
                name = read_str()
                obj[name] = read_payload(t)
            return obj
        if tag_id == 11:
            n = struct.unpack(">i", read_bytes(4))[0]
            pos += n * 4
            return f"<int[{n}]>"
        if tag_id == 12:
            n = struct.unpack(">i", read_bytes(4))[0]
            pos += n * 8
            return f"<long[{n}]>"
        return None

    try:
        root_type = struct.unpack(">B", read_bytes(1))[0]
        if root_type != 10:
            return []
        _ = read_str()
        root = read_payload(10)
        servers = root.get("servers", []) if isinstance(root, dict) else []
        cleaned = []
        for s in servers:
            if isinstance(s, dict) and s.get("ip"):
                cleaned.append(
                    {
                        "name": str(s.get("name") or s.get("ip")),
                        "ip": str(s.get("ip")),
                        "hasIcon": bool(s.get("icon")),
                        "icon": str(s.get("icon") or ""),
                    }
                )
        return cleaned
    except Exception:
        return []


def check_rules(rules: Optional[list[dict[str, Any]]]) -> bool:
    if not rules:
        return True
    allowed = False
    os_name = "windows" if platform.system() == "Windows" else platform.system().lower()
    arch = "x86" if platform.machine().lower() in ("x86", "i386", "i686") else "x64"
    os_ver = platform.version()

    for rule in rules:
        action = rule.get("action", "allow")
        matches = True

        # Skip feature-gated rules (demo user, custom resolution, quick play) unless handled explicitly
        if "features" in rule:
            matches = False

        os_rule = rule.get("os")
        if matches and isinstance(os_rule, dict) and os_rule:
            if "name" in os_rule and os_rule["name"] != os_name:
                matches = False
            if matches and "arch" in os_rule:
                rule_arch = os_rule["arch"]
                if rule_arch == "x86" and arch != "x86":
                    matches = False
                elif rule_arch in ("arm64", "aarch64"):
                    matches = False
            if matches and "version" in os_rule:
                try:
                    if not re.search(os_rule["version"], os_ver):
                        matches = False
                except re.error:
                    pass

        if matches:
            allowed = action == "allow"

    return allowed


def maven_to_path(coord: str) -> str:
    parts = coord.split(":")
    group = parts[0].replace(".", "/")
    artifact = parts[1]
    version = parts[2]
    classifier = f"-{parts[3]}" if len(parts) > 3 else ""
    return f"{group}/{artifact}/{version}/{artifact}-{version}{classifier}.jar"


@dataclass
class AccountInfo:
    uuid: str
    username: str
    displayName: str
    type: str  # 'microsoft' | 'free' | 'offline'
    source: str  # 'tlauncher' | 'neo'
    hasToken: bool = False


class LauncherEngine:
    def __init__(self) -> None:
        self.mc_dir = default_minecraft_dir()
        self.tl_dir = default_tlauncher_dir()
        self.cfg_dir = default_app_config_dir()
        self.cfg_dir.mkdir(parents=True, exist_ok=True)
        self.cfg_path = self.cfg_dir / "config.json"

        self.config = self._load_or_init_config()
        if self.config.get("minecraftDir"):
            candidate = Path(self.config["minecraftDir"])
            if candidate.exists():
                self.mc_dir = candidate

        self.game_process: Optional[subprocess.Popen[str]] = None
        self.game_version_running: Optional[str] = None
        self._last_launch_logs: list[str] = []
        self._lock = threading.Lock()

    def _load_or_init_config(self) -> dict[str, Any]:
        tl_props = parse_properties(self.tl_dir / "tlauncher-2.0.properties")
        total_ram = get_system_ram_mb()

        default_ram = 4096
        if "minecraft.memory.ram3" in tl_props:
            try:
                default_ram = max(1024, min(int(tl_props["minecraft.memory.ram3"]), total_ram - 1024))
            except ValueError:
                pass

        w, h = 1280, 720
        if "minecraft.size" in tl_props and ";" in tl_props["minecraft.size"]:
            try:
                pw, ph = tl_props["minecraft.size"].split(";", 1)
                w, h = int(pw), int(ph)
            except ValueError:
                pass

        defaults: dict[str, Any] = {
            "minecraftDir": str(self.mc_dir),
            "ramMb": default_ram,
            "minRamMb": 1024,
            "gcPreset": "zgc",  # 'zgc' | 'g1gc' | 'balanced' | 'custom'
            "customJvmArgs": "",
            "windowWidth": w,
            "windowHeight": h,
            "fullscreen": tl_props.get("minecraft.fullscreen", "false").lower() == "true",
            "onLaunch": "keep",  # 'keep' | 'minimize' | 'hide'
            "accent": "emerald",  # 'emerald' | 'cyan' | 'amethyst' | 'amber' | 'rose' | 'custom'
            "customAccent": "#10b981",
            "themePreset": "obsidian",  # 'obsidian' | 'midnight' | 'amoled' | 'graphite' | 'light'
            "borderRadius": "rounded",  # 'sharp' | 'rounded' | 'pill'
            "heroStyle": "aurora",  # 'aurora' | 'grid' | 'minimal'
            "compactMode": False,
            "language": "ru" if tl_props.get("locale1", "ru") == "ru" else "en",
            "selectedVersion": tl_props.get("login.version.game", ""),
            "selectedAccountUuid": "",
            "favorites": [],
            "customJavaPath": "",
            "offlineAccounts": [],
            "githubRepo": "",
            "checkUpdatesOnStart": True,
        }

        self.config = defaults
        if self.cfg_path.exists():
            try:
                loaded = json.loads(self.cfg_path.read_text(encoding="utf-8"))
                self.config.update(loaded)
            except Exception:
                pass
        else:
            self.save_config()
        return self.config

    def save_config(self, cfg: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        if cfg is not None:
            self.config.update(cfg)
            if cfg.get("minecraftDir"):
                p = Path(cfg["minecraftDir"])
                if p.exists():
                    self.mc_dir = p
        self.cfg_dir.mkdir(parents=True, exist_ok=True)
        self.cfg_path.write_text(json.dumps(self.config, indent=2, ensure_ascii=False), encoding="utf-8")
        return self.config

    def _read_tl_profiles(self) -> dict[str, Any]:
        p = self.mc_dir / "TlauncherProfiles.json"
        if not p.exists():
            return {}
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def get_accounts(self) -> list[dict[str, Any]]:
        accounts: list[AccountInfo] = []
        seen_uuids: set[str] = set()

        tl_data = self._read_tl_profiles()
        for uid, acc in (tl_data.get("accounts") or {}).items():
            uname = acc.get("displayName") or acc.get("username") or "Player"
            acc_type = acc.get("type", "free")
            has_token = bool((acc.get("minecraftServicesToken") or {}).get("accessToken"))
            accounts.append(
                AccountInfo(
                    uuid=acc.get("uuid") or uid,
                    username=uname,
                    displayName=uname,
                    type="microsoft" if acc_type == "microsoft" else "offline",
                    source="tlauncher",
                    hasToken=has_token,
                )
            )
            seen_uuids.add(acc.get("uuid") or uid)

        for acc in self.config.get("offlineAccounts", []):
            uid = acc.get("uuid") or offline_uuid(acc["username"])
            if uid not in seen_uuids:
                accounts.append(
                    AccountInfo(
                        uuid=uid,
                        username=acc["username"],
                        displayName=acc["username"],
                        type="offline",
                        source="neo",
                        hasToken=False,
                    )
                )
                seen_uuids.add(uid)

        selected = self.config.get("selectedAccountUuid") or tl_data.get("selectedAccountUUID") or ""
        if not any(a.uuid == selected for a in accounts) and accounts:
            selected = accounts[0].uuid
            self.config["selectedAccountUuid"] = selected
            self.save_config()

        return [
            {**asdict(a), "selected": a.uuid == selected}
            for a in accounts
        ]

    def add_offline_account(self, username: str) -> dict[str, Any]:
        clean = re.sub(r"[^A-Za-z0-9_]", "", username.strip())[:16]
        if len(clean) < 2:
            raise ValueError("Никнейм должен содержать минимум 2 латинских символа или цифры.")
        uid = offline_uuid(clean)
        existing = self.config.get("offlineAccounts", [])
        if not any(a.get("uuid") == uid for a in existing):
            existing.append({"username": clean, "uuid": uid})
            self.config["offlineAccounts"] = existing
        self.config["selectedAccountUuid"] = uid
        self.save_config()
        return {"ok": True, "uuid": uid, "username": clean}

    def remove_offline_account(self, uid: str) -> dict[str, Any]:
        existing = [a for a in self.config.get("offlineAccounts", []) if a.get("uuid") != uid]
        self.config["offlineAccounts"] = existing
        if self.config.get("selectedAccountUuid") == uid:
            self.config["selectedAccountUuid"] = ""
        self.save_config()
        return {"ok": True}

    def _resolve_account_credentials(self, account_uuid: Optional[str] = None) -> dict[str, str]:
        tl_data = self._read_tl_profiles()
        target_uuid = account_uuid or self.config.get("selectedAccountUuid") or tl_data.get("selectedAccountUUID") or ""
        tl_accounts = tl_data.get("accounts") or {}

        for uid, acc in tl_accounts.items():
            real_uid = acc.get("uuid") or uid
            if real_uid == target_uuid:
                if acc.get("type") == "microsoft":
                    mc_token = (acc.get("minecraftServicesToken") or {}).get("accessToken") or "0"
                    return {
                        "username": acc.get("displayName") or "Player",
                        "uuid": real_uid,
                        "accessToken": mc_token,
                        "userType": "msa",
                    }
                return {
                    "username": acc.get("displayName") or acc.get("username") or "Player",
                    "uuid": real_uid,
                    "accessToken": "0",
                    "userType": "legacy",
                }

        for acc in self.config.get("offlineAccounts", []):
            if acc.get("uuid") == target_uuid:
                return {
                    "username": acc["username"],
                    "uuid": acc["uuid"],
                    "accessToken": "0",
                    "userType": "legacy",
                }

        # Fallback to first available
        accs = self.get_accounts()
        if accs:
            return self._resolve_account_credentials(accs[0]["uuid"])
        return {
            "username": "Player",
            "uuid": offline_uuid("Player"),
            "accessToken": "0",
            "userType": "legacy",
        }

    def _read_version_meta(self, version_dir: Path) -> Optional[dict[str, Any]]:
        vid = version_dir.name
        json_path = version_dir / f"{vid}.json"
        if not json_path.exists():
            return None
        try:
            vjson = json.loads(json_path.read_text(encoding="utf-8"))
        except Exception:
            return None

        ta_path = version_dir / "TLauncherAdditional.json"
        ta: dict[str, Any] = {}
        if ta_path.exists():
            try:
                ta = json.loads(ta_path.read_text(encoding="utf-8"))
            except Exception:
                pass

        is_modpack = isinstance(ta.get("modpack"), dict)
        main_class = vjson.get("mainClass", "")
        loader = "Vanilla"
        if "quiltmc" in main_class:
            loader = "Quilt"
        elif "fabricmc" in main_class:
            loader = "Fabric"
        elif "cpw.mods" in main_class or "minecraftforge" in main_class or "neoforged" in main_class:
            m_types = [t.get("name", "").lower() for t in ((ta.get("modpack") or {}).get("version") or {}).get("minecraftVersionTypes", [])]
            loader = "NeoForge" if ("neoforge" in vid.lower() or "neoforge" in m_types) else "Forge"
        elif "launchwrapper" in main_class and "optifine" in vid.lower():
            loader = "OptiFine"
        elif is_modpack:
            loader = "Modpack"

        game_dir = version_dir if is_modpack else self.mc_dir
        mods_dir = version_dir / "mods" if is_modpack else self.mc_dir / "mods"
        saves_dir = version_dir / "saves" if is_modpack else self.mc_dir / "saves"
        shaders_dir = version_dir / "shaderpacks" if is_modpack else self.mc_dir / "shaderpacks"
        rp_dir = version_dir / "resourcepacks" if is_modpack else self.mc_dir / "resourcepacks"

        mod_count = 0
        if is_modpack and mods_dir.exists():
            mod_count = sum(1 for f in mods_dir.iterdir() if f.is_file() and f.name.endswith((".jar", ".jar.disabled")))
            if mod_count == 0 and ta.get("source") != "tl_neo_curseforge":
                mod_count = len(((ta["modpack"].get("version") or {}).get("mods")) or [])
        elif is_modpack and isinstance(ta.get("modpack"), dict):
            mod_count = len(((ta["modpack"].get("version") or {}).get("mods")) or [])

        save_count = sum(1 for d in saves_dir.iterdir() if d.is_dir()) if saves_dir.exists() else 0
        shader_count = sum(1 for f in shaders_dir.iterdir() if f.is_file() or f.is_dir()) if shaders_dir.exists() else 0
        rp_count = sum(1 for f in rp_dir.iterdir() if f.is_file() or f.is_dir()) if rp_dir.exists() else 0

        jar_path = version_dir / f"{vid}.jar"
        base_mc_version = (
            ((ta.get("modpack") or {}).get("version") or {}).get("gameVersionDTO", {}).get("name")
            or ta.get("jar")
            or vjson.get("jar")
            or vjson.get("inheritsFrom")
            or vid
        )

        java_comp = (vjson.get("javaVersion") or {}).get("component") or "java-runtime-delta"
        java_major = (vjson.get("javaVersion") or {}).get("majorVersion") or 21
        if "javaVersion" not in vjson and vjson.get("inheritsFrom"):
            parent_p = self.mc_dir / "versions" / str(vjson["inheritsFrom"]) / f"{vjson['inheritsFrom']}.json"
            if parent_p.exists():
                try:
                    pvj = json.loads(parent_p.read_text(encoding="utf-8"))
                    java_comp = (pvj.get("javaVersion") or {}).get("component") or java_comp
                    java_major = (pvj.get("javaVersion") or {}).get("majorVersion") or java_major
                except Exception:
                    pass

        custom_ram = 0
        if is_modpack and (ta.get("modpack") or {}).get("modpackMemory"):
            try:
                custom_ram = int((ta.get("modpack") or {}).get("memory") or 0)
            except (ValueError, TypeError):
                custom_ram = 0

        favorites = set(self.config.get("favorites", []))

        return {
            "id": vid,
            "baseVersion": base_mc_version,
            "type": vjson.get("type", "release"),
            "loader": loader,
            "isModpack": is_modpack,
            "customRamMb": custom_ram,
            "hasJar": jar_path.exists(),
            "needsDownload": not jar_path.exists() and bool((vjson.get("downloads") or {}).get("client", {}).get("url")),
            "javaComponent": java_comp,
            "javaMajor": java_major,
            "modCount": mod_count,
            "saveCount": save_count,
            "shaderCount": shader_count,
            "resourcePackCount": rp_count,
            "gameDir": str(game_dir),
            "versionDir": str(version_dir),
            "updatedAt": int(json_path.stat().st_mtime),
            "favorite": vid in favorites,
        }

    def get_versions(self) -> list[dict[str, Any]]:
        versions_dir = self.mc_dir / "versions"
        if not versions_dir.exists():
            return []
        items: list[dict[str, Any]] = []
        for d in versions_dir.iterdir():
            if d.is_dir():
                meta = self._read_version_meta(d)
                if meta:
                    items.append(meta)
        items.sort(key=lambda x: (not x["favorite"], -x["updatedAt"], x["id"].lower()))
        return items

    def get_version_content(self, version_id: str) -> dict[str, Any]:
        version_dir = self.mc_dir / "versions" / version_id
        meta = self._read_version_meta(version_dir)
        if not meta:
            return {"mods": [], "saves": [], "resourcepacks": [], "shaderpacks": [], "servers": []}

        game_dir = Path(meta["gameDir"])
        mods: list[dict[str, Any]] = []
        mods_dir = game_dir / "mods"
        if mods_dir.exists():
            for f in sorted(mods_dir.iterdir(), key=lambda p: p.name.lower()):
                if f.is_file() and (f.name.endswith(".jar") or f.name.endswith(".jar.disabled")):
                    enabled = f.name.endswith(".jar")
                    mods.append(
                        {
                            "filename": f.name,
                            "name": f.name[:-4] if enabled else f.name[:-13],
                            "enabled": enabled,
                            "sizeKb": max(1, f.stat().st_size // 1024),
                            "path": str(f),
                        }
                    )

        saves: list[dict[str, Any]] = []
        saves_dir = game_dir / "saves"
        if saves_dir.exists():
            for d in sorted(saves_dir.iterdir(), key=lambda p: -p.stat().st_mtime):
                if d.is_dir():
                    saves.append(
                        {
                            "name": d.name,
                            "path": str(d),
                            "updatedAt": int(d.stat().st_mtime),
                        }
                    )

        rps: list[dict[str, Any]] = []
        rp_dir = game_dir / "resourcepacks"
        if rp_dir.exists():
            for f in sorted(rp_dir.iterdir(), key=lambda p: p.name.lower()):
                size_kb = max(1, f.stat().st_size // 1024) if f.is_file() else 0
                rps.append({"name": f.name, "filename": f.name, "sizeKb": size_kb, "path": str(f)})

        shaders: list[dict[str, Any]] = []
        sh_dir = game_dir / "shaderpacks"
        if sh_dir.exists():
            for f in sorted(sh_dir.iterdir(), key=lambda p: p.name.lower()):
                if not f.name.endswith(".txt"):
                    size_kb = max(1, f.stat().st_size // 1024) if f.is_file() else 0
                    shaders.append({"name": f.name, "filename": f.name, "sizeKb": size_kb, "path": str(f)})

        servers = parse_nbt_servers(game_dir / "servers.dat")
        if not servers and game_dir != self.mc_dir:
            servers = parse_nbt_servers(self.mc_dir / "servers.dat")

        return {
            "versionId": version_id,
            "gameDir": str(game_dir),
            "mods": mods,
            "saves": saves,
            "resourcepacks": rps,
            "shaderpacks": shaders,
            "servers": servers,
        }

    @staticmethod
    def _safe_child_path(base_dir: Path, name: str) -> Path:
        raw = str(name or "")
        if not raw or "/" in raw or "\\" in raw or raw in (".", ".."):
            raise ValueError("Недопустимое имя файла")
        base_res = base_dir.resolve()
        target = (base_res / raw).resolve()
        if target == base_res or base_res not in target.parents:
            raise ValueError("Небезопасный путь к файлу")
        return target

    @staticmethod
    def _is_safe_version_id(version_id: str) -> bool:
        vid = str(version_id or "")
        return bool(vid) and "/" not in vid and "\\" not in vid and vid not in (".", "..") and ".." not in Path(vid).parts

    def toggle_mod(self, version_id: str, filename: str) -> dict[str, Any]:
        if not self._is_safe_version_id(version_id):
            return {"ok": False, "error": "Недопустимое имя версии"}
        content = self.get_version_content(version_id)
        mods_dir = Path(content["gameDir"]) / "mods"
        try:
            target = self._safe_child_path(mods_dir, filename)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        if not target.exists():
            return {"ok": False, "error": "Файл мода не найден"}

        if filename.endswith(".jar"):
            new_path = self._safe_child_path(mods_dir, filename + ".disabled")
        elif filename.endswith(".jar.disabled"):
            new_path = self._safe_child_path(mods_dir, filename[: -len(".disabled")])
        else:
            return {"ok": False, "error": "Неподдерживаемое расширение"}

        target.rename(new_path)
        return {"ok": True, "newFilename": new_path.name}

    def import_local_content(self, version_id: str, kind: str, file_paths: list[str]) -> dict[str, Any]:
        if kind not in ("mods", "resourcepacks", "shaderpacks"):
            return {"ok": False, "error": "Неизвестный тип контента"}
        if not self._is_safe_version_id(version_id):
            return {"ok": False, "error": "Недопустимое имя версии"}
        content = self.get_version_content(version_id)
        if not content.get("gameDir"):
            return {"ok": False, "error": "Версия не найдена"}
        dest_dir = Path(content["gameDir"]) / kind
        dest_dir.mkdir(parents=True, exist_ok=True)
        copied: list[str] = []
        for raw_p in file_paths:
            src = Path(raw_p)
            if src.exists() and src.is_file():
                dst = self._safe_child_path(dest_dir, src.name)
                shutil.copy2(src, dst)
                copied.append(src.name)
        return {"ok": True, "copied": copied}

    def delete_content_item(self, version_id: str, kind: str, filename: str) -> dict[str, Any]:
        if kind not in ("mods", "resourcepacks", "shaderpacks"):
            return {"ok": False, "error": "Неизвестный тип контента"}
        if not self._is_safe_version_id(version_id):
            return {"ok": False, "error": "Недопустимое имя версии"}
        content = self.get_version_content(version_id)
        try:
            target = self._safe_child_path(Path(content["gameDir"]) / kind, filename)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        if not target.exists():
            return {"ok": False, "error": "Файл не найден"}
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        return {"ok": True}

    def get_java_runtimes(self) -> list[dict[str, str]]:
        runtimes: list[dict[str, str]] = []
        rt_root = self.mc_dir / "runtime"
        if rt_root.exists():
            for comp_dir in rt_root.iterdir():
                if comp_dir.is_dir():
                    for cand in comp_dir.rglob("java.exe"):
                        runtimes.append(
                            {
                                "name": comp_dir.name,
                                "path": str(cand),
                            }
                        )
                        break
        tl_jre = self.tl_dir / "starter" / "jre_default"
        if tl_jre.exists():
            for cand in tl_jre.rglob("java.exe"):
                runtimes.append({"name": f"tlauncher-{cand.parent.parent.name}", "path": str(cand)})
                break
        return runtimes

    def _find_java_for_version(
        self,
        vjson: dict[str, Any],
        prefer_console: bool = True,
        on_progress: Optional[Callable[[str, int], None]] = None,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> str:
        custom = (self.config.get("customJavaPath") or "").strip()
        if custom and Path(custom).exists():
            return custom

        exe_name = "java.exe" if prefer_console else "javaw.exe"
        java_info = vjson.get("javaVersion") or {}
        comp = java_info.get("component")
        req_major = int(java_info.get("majorVersion") or 0)

        # 1. Exact Mojang runtime component match
        if comp:
            comp_dir = self.mc_dir / "runtime" / comp
            if comp_dir.exists():
                for cand in comp_dir.rglob(exe_name):
                    return str(cand)

        # 2. Exact Eclipse Temurin major version match
        if req_major:
            temurin_dir = self.mc_dir / "runtime" / f"temurin-{req_major}"
            if temurin_dir.exists():
                for cand in temurin_dir.rglob(exe_name):
                    return str(cand)

        # 3. Auto-download required Java major version from Adoptium (all-in-one experience!)
        if req_major in (8, 17, 21, 25):
            if on_log:
                on_log(f"[NeoLauncher] Java {req_major} не найдена — автоматическая загрузка Eclipse Temurin {req_major}...")
            try:
                from java_service import ensure_java_for_major

                def _java_prog(msg: str, pct: int) -> None:
                    if on_progress:
                        # Map 0..100% into 8..12% range of launch progress
                        on_progress(msg, min(12, 8 + int((pct / 100.0) * 4)))

                return ensure_java_for_major(
                    self.mc_dir,
                    req_major,
                    prefer_console=prefer_console,
                    on_progress=_java_prog,
                )
            except Exception as exc:
                if on_log:
                    on_log(f"[NeoLauncher][WARN] Не удалось автозагрузить Java {req_major}: {exc}")

        # 4. Fallback: any runtime in .minecraft/runtime
        rt_root = self.mc_dir / "runtime"
        if rt_root.exists():
            for cand in rt_root.rglob(exe_name):
                return str(cand)

        tl_jre = self.tl_dir / "starter" / "jre_default"
        if tl_jre.exists():
            for cand in tl_jre.rglob(exe_name):
                return str(cand)

        found = shutil.which("java")
        if found:
            return found
        raise FileNotFoundError(
            f"Не найдена Java {req_major or ''}. Установите нужную версию в Настройках или укажите путь к java.exe."
        )

    def _merge_version_json(self, version_id: str) -> dict[str, Any]:
        v_path = self.mc_dir / "versions" / version_id / f"{version_id}.json"
        if not v_path.exists():
            try:
                from curseforge_service import ensure_vanilla_json

                ensure_vanilla_json(self.mc_dir, version_id)
            except Exception:
                pass
        vjson = json.loads(v_path.read_text(encoding="utf-8"))
        parent_id = vjson.get("inheritsFrom")
        if not parent_id:
            return vjson

        parent = self._merge_version_json(parent_id)
        merged = dict(parent)
        for k, v in vjson.items():
            if k == "libraries":
                merged["libraries"] = list(v) + list(parent.get("libraries", []))
            elif k == "arguments":
                p_args = parent.get("arguments", {})
                merged["arguments"] = {
                    "jvm": list(p_args.get("jvm", [])) + list(v.get("jvm", [])),
                    "game": list(p_args.get("game", [])) + list(v.get("game", [])),
                }
            else:
                merged[k] = v
        return merged

    def _download_file(
        self,
        url: str,
        dest: Path,
        expected_sha1: Optional[str] = None,
        retries: int = 3,
        timeout: int = 30,
    ) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        last_exc: Optional[Exception] = None
        part = dest.with_name(f"{dest.name}.{threading.get_ident()}.part")
        expected = (expected_sha1 or "").strip().lower()
        for attempt in range(1, max(1, retries) + 1):
            try:
                req = Request(url, headers={"User-Agent": "NeoLauncher/1.4.3"})
                hasher = hashlib.sha1() if expected else None
                with urlopen(req, timeout=timeout) as resp, open(part, "wb") as out:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        out.write(chunk)
                        if hasher is not None:
                            hasher.update(chunk)
                if hasher is not None and hasher.hexdigest().lower() != expected:
                    raise ValueError(f"SHA1 mismatch for {dest.name}")
                os.replace(part, dest)
                return
            except Exception as exc:
                last_exc = exc
                part.unlink(missing_ok=True)
                if attempt < retries:
                    time.sleep(0.35 * attempt)
        if last_exc:
            raise last_exc

    @staticmethod
    def _file_sha1(path: Path) -> str:
        h = hashlib.sha1()
        with open(path, "rb") as fh:
            while True:
                chunk = fh.read(65536)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest().lower()

    def _resolve_library_path(self, rel_path: str) -> Path:
        norm = rel_path.replace("\\", "/").lstrip("/")
        if norm.startswith("libraries/"):
            return self.mc_dir / norm
        return self.mc_dir / "libraries" / norm

    def _extract_natives(self, jar_path: Path, natives_dir: Path, exclude: list[str]) -> None:
        if not jar_path.exists():
            return
        natives_dir.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(jar_path, "r") as zf:
                for member in zf.namelist():
                    if member.endswith("/"):
                        continue
                    if any(member.startswith(ex) for ex in exclude):
                        continue
                    if member.endswith((".dll", ".so", ".dylib")):
                        target = natives_dir / Path(member).name
                        with zf.open(member) as src, open(target, "wb") as dst:
                            shutil.copyfileobj(src, dst)
        except Exception:
            pass

    def _expand_args(self, items: list[Any], vars_map: dict[str, str]) -> list[str]:
        out: list[str] = []
        for item in items:
            if isinstance(item, str):
                val = item
                for k, v in vars_map.items():
                    val = val.replace(f"${{{k}}}", v)
                out.append(val)
            elif isinstance(item, dict):
                if not check_rules(item.get("rules")):
                    continue
                vals = item.get("value") if "value" in item else item.get("values")
                if isinstance(vals, str):
                    vals = [vals]
                if isinstance(vals, list):
                    for raw in vals:
                        val = str(raw)
                        for k, v in vars_map.items():
                            val = val.replace(f"${{{k}}}", v)
                        out.append(val)
        return out

    def launch_version(
        self,
        version_id: str,
        on_progress: Callable[[str, int], None],
        on_log: Callable[[str], None],
        on_exit: Callable[[int], None],
        server_ip: Optional[str] = None,
    ) -> None:
        if self.game_process and self.game_process.poll() is None:
            raise RuntimeError(f"Игра ({self.game_version_running}) уже запущена.")

        def worker() -> None:
            try:
                on_progress("Чтение конфигурации версии...", 5)
                version_dir = self.mc_dir / "versions" / version_id
                vjson = self._merge_version_json(version_id)
                ta_path = version_dir / "TLauncherAdditional.json"
                ta: dict[str, Any] = {}
                if ta_path.exists():
                    try:
                        ta = json.loads(ta_path.read_text(encoding="utf-8"))
                    except Exception:
                        pass

                is_modpack = isinstance(ta.get("modpack"), dict)
                game_dir = version_dir if is_modpack else self.mc_dir
                game_dir.mkdir(parents=True, exist_ok=True)

                # Pre-launch check: auto-upgrade Fabric/Quilt loader & missing mod dependencies
                if is_modpack or (game_dir / "mods").exists():
                    on_progress("Проверка требований модов...", 8)
                    try:
                        from curseforge_service import verify_and_fix_profile_requirements

                        fix = verify_and_fix_profile_requirements(
                            self.mc_dir,
                            version_id,
                            on_log=on_log,
                            auto_download_deps=True,
                        )
                        if fix.get("upgradedLoader"):
                            vjson = self._merge_version_json(version_id)
                    except Exception as exc:
                        on_log(f"[NeoLauncher][WARN] Проверка требований: {exc}")

                java_exe = self._find_java_for_version(
                    vjson,
                    prefer_console=True,
                    on_progress=on_progress,
                    on_log=on_log,
                )
                on_log(f"[NeoLauncher] Используется Java: {java_exe}")

                # Ensure client jar exists
                on_progress("Проверка клиентского JAR...", 12)
                jar_candidates = [
                    version_dir / f"{version_id}.jar",
                    self.mc_dir / "versions" / str(vjson.get("jar", "")) / f"{vjson.get('jar', '')}.jar"
                    if vjson.get("jar")
                    else None,
                    self.mc_dir / "versions" / str(vjson.get("inheritsFrom", "")) / f"{vjson.get('inheritsFrom', '')}.jar"
                    if vjson.get("inheritsFrom")
                    else None,
                ]
                client_jar = next((p for p in jar_candidates if p and p.is_file()), None)
                if not client_jar:
                    dl_url = (vjson.get("downloads") or {}).get("client", {}).get("url")
                    jar_owner = vjson.get("inheritsFrom") or vjson.get("jar") or version_id
                    target_jar = self.mc_dir / "versions" / str(jar_owner) / f"{jar_owner}.jar"
                    if dl_url:
                        on_progress(f"Загрузка {jar_owner}.jar...", 18)
                        on_log(f"[NeoLauncher] Загрузка клиентского JAR: {dl_url}")
                        self._download_file(dl_url, target_jar)
                        client_jar = target_jar
                    else:
                        raise FileNotFoundError(f"Не найден JAR-файл версии: {target_jar}")

                # Resolve libraries + natives
                natives_base = version_dir / "natives"
                natives_java = natives_base / "java"
                natives_java.mkdir(parents=True, exist_ok=True)
                (natives_base / "jna").mkdir(parents=True, exist_ok=True)
                (natives_base / "lwjgl").mkdir(parents=True, exist_ok=True)
                (natives_base / "netty").mkdir(parents=True, exist_ok=True)

                cp_entries: list[str] = []
                libs = vjson.get("libraries", [])
                download_tasks: list[tuple[str, list[str], Path, Optional[str]]] = []
                native_extractions: list[tuple[Path, list[str]]] = []

                for lib in libs:
                    if not check_rules(lib.get("rules")):
                        continue

                    artifact = (lib.get("downloads") or {}).get("artifact") or lib.get("artifact")
                    if isinstance(artifact, dict) and artifact.get("path"):
                        lib_path = self._resolve_library_path(artifact["path"])
                        sha1 = artifact.get("sha1")
                        if not lib_path.exists() and artifact.get("url"):
                            download_tasks.append((lib.get("name", lib_path.name), [artifact["url"]], lib_path, sha1))
                        s = str(lib_path)
                        if s not in cp_entries:
                            cp_entries.append(s)
                    elif lib.get("name") and not lib.get("natives"):
                        rel_mvn = maven_to_path(lib["name"])
                        lib_path = self._resolve_library_path(rel_mvn)
                        if not lib_path.exists():
                            base_urls = []
                            if lib.get("url"):
                                base_urls.append(str(lib["url"]).rstrip("/") + "/")
                            base_urls.extend(["https://libraries.minecraft.net/", "https://repo1.maven.org/maven2/"])
                            download_tasks.append((lib["name"], [b + rel_mvn for b in base_urls], lib_path, None))
                        s = str(lib_path)
                        if s not in cp_entries:
                            cp_entries.append(s)

                    # Natives classifier handling (for older MC versions)
                    natives_map = lib.get("natives")
                    if isinstance(natives_map, dict) and "windows" in natives_map:
                        arch_key = natives_map["windows"].replace("${arch}", "64")
                        classifiers = (lib.get("downloads") or {}).get("classifiers") or {}
                        nat_info = classifiers.get(arch_key)
                        if isinstance(nat_info, dict) and nat_info.get("path"):
                            nat_path = self._resolve_library_path(nat_info["path"])
                            if not nat_path.exists() and nat_info.get("url"):
                                download_tasks.append(
                                    (f"{lib.get('name', nat_path.name)} (natives)", [nat_info["url"]], nat_path, nat_info.get("sha1"))
                                )
                            exclude = (lib.get("extract") or {}).get("exclude", [])
                            native_extractions.append((nat_path, exclude))

                if download_tasks:
                    total_dl = len(download_tasks)
                    done_dl = 0
                    failed_libs: list[str] = []
                    on_log(f"[NeoLauncher] Параллельная загрузка библиотек ({total_dl} шт.)...")

                    def _dl_lib(task: tuple[str, list[str], Path, Optional[str]]) -> tuple[str, bool, str]:
                        label, urls, dest, sha1 = task
                        last_err = ""
                        for u in urls:
                            try:
                                self._download_file(u, dest, expected_sha1=sha1, retries=2)
                                return (label, True, "")
                            except Exception as exc:
                                last_err = str(exc)
                                dest.unlink(missing_ok=True)
                        return (label, False, last_err)

                    with ThreadPoolExecutor(max_workers=8) as pool:
                        futs = [pool.submit(_dl_lib, t) for t in download_tasks]
                        for fut in as_completed(futs):
                            done_dl += 1
                            label, ok, err = fut.result()
                            if not ok:
                                failed_libs.append(f"{label}: {err}")
                                on_log(f"[NeoLauncher][WARN] Не удалось скачать {label}: {err}")
                            pct = 20 + int((done_dl / total_dl) * 55)
                            on_progress(f"Загрузка библиотек ({done_dl}/{total_dl})...", pct)
                    if failed_libs:
                        on_log(f"[NeoLauncher][WARN] Не удалось загрузить {len(failed_libs)} библ., попытка запуска продолжится.")
                else:
                    on_progress("Все библиотеки на месте", 75)

                for nat_path, exclude in native_extractions:
                    self._extract_natives(nat_path, natives_java, exclude)

                cp_entries = [p for p in cp_entries if Path(p).exists()]
                cp_entries.append(str(client_jar))
                classpath = os.pathsep.join(cp_entries)

                # Ensure asset index & missing asset objects exist
                on_progress("Проверка ресурсов (assets)...", 78)
                assets_dir = self.mc_dir / "assets"
                asset_index_info = vjson.get("assetIndex") or {}
                asset_index_id = asset_index_info.get("id") or vjson.get("assets") or "legacy"
                index_file = assets_dir / "indexes" / f"{asset_index_id}.json"
                if not index_file.exists() and asset_index_info.get("url"):
                    on_log(f"[NeoLauncher] Загрузка индекса ресурсов {asset_index_id}...")
                    self._download_file(asset_index_info["url"], index_file, expected_sha1=asset_index_info.get("sha1"))

                if index_file.exists():
                    try:
                        idx_data = json.loads(index_file.read_text(encoding="utf-8"))
                        objs = idx_data.get("objects") or {}
                        missing_objs = []
                        for _name, meta in objs.items():
                            h = meta.get("hash", "")
                            if len(h) >= 2:
                                obj_path = assets_dir / "objects" / h[:2] / h
                                if not obj_path.exists():
                                    missing_objs.append((h, obj_path))
                        if missing_objs:
                            on_log(f"[NeoLauncher] Загрузка недостающих ресурсов ({len(missing_objs)} файлов)...")
                            total_m = len(missing_objs)
                            done_m = 0
                            with ThreadPoolExecutor(max_workers=12) as pool:
                                futures = [
                                    pool.submit(
                                        self._download_file,
                                        f"https://resources.download.minecraft.net/{h[:2]}/{h}",
                                        p,
                                        h,
                                        2,
                                    )
                                    for h, p in missing_objs
                                ]
                                for fut in as_completed(futures):
                                    done_m += 1
                                    try:
                                        fut.result()
                                    except Exception:
                                        pass
                                    if done_m % 40 == 0 or done_m == total_m:
                                        pct_a = 78 + int((done_m / total_m) * 15)
                                        on_progress(f"Загрузка ресурсов ({done_m}/{total_m})...", pct_a)
                    except Exception:
                        pass

                # Account credentials
                creds = self._resolve_account_credentials()
                ram_mb = int(self.config.get("ramMb", 4096))
                if (ta.get("modpack") or {}).get("modpackMemory"):
                    try:
                        override_ram = int((ta.get("modpack") or {}).get("memory") or 0)
                        if override_ram >= 512:
                            ram_mb = override_ram
                    except (ValueError, TypeError):
                        pass
                min_ram_mb = min(ram_mb, int(self.config.get("minRamMb", 1024)))

                vars_map = {
                    "auth_player_name": creds["username"],
                    "version_name": version_id,
                    "game_directory": str(game_dir),
                    "assets_root": str(assets_dir),
                    "assets_index_name": str(asset_index_id),
                    "auth_uuid": creds["uuid"],
                    "auth_access_token": creds["accessToken"],
                    "clientid": "null",
                    "auth_xuid": "null",
                    "user_type": creds["userType"],
                    "version_type": vjson.get("type", "release"),
                    "natives_directory": str(natives_base),
                    "launcher_name": "minecraft-launcher",
                    "launcher_version": "2.3.173",
                    "classpath": classpath,
                    "user_properties": "{}",
                }

                # Build JVM args
                jvm_args: list[str] = [
                    "-Dos.name=Windows 10",
                    "-Dos.version=10.0",
                    "-Dfml.ignoreInvalidMinecraftCertificates=true",
                    "-Dfml.ignorePatchDiscrepancies=true",
                    "-Djava.net.preferIPv4Stack=true",
                ]

                if vjson.get("arguments") and isinstance(vjson["arguments"].get("jvm"), list):
                    expanded_jvm = self._expand_args(vjson["arguments"]["jvm"], vars_map)
                    # Note: some TLauncher JSONs put ${natives_directory} directly without /java; keep consistent
                    jvm_args.extend(expanded_jvm)
                else:
                    jvm_args.extend(
                        [
                            f"-Djava.library.path={natives_java}",
                            "-cp",
                            classpath,
                        ]
                    )

                # Ensure -cp is present
                if "-cp" not in jvm_args and "-classpath" not in jvm_args:
                    jvm_args.extend(["-cp", classpath])

                # Add memory and GC preset
                jvm_args.extend([f"-Xms{min_ram_mb}M", f"-Xmx{ram_mb}M"])
                java_major = int((vjson.get("javaVersion") or {}).get("majorVersion") or 21)
                gc_preset = self.config.get("gcPreset", "zgc")
                if gc_preset == "zgc" and java_major >= 17:
                    jvm_args.extend(["-XX:+UseZGC", "-XX:+AlwaysPreTouch"])
                elif gc_preset in ("g1gc", "zgc"):
                    jvm_args.extend(
                        [
                            "-XX:+UseG1GC",
                            "-XX:+ParallelRefProcEnabled",
                            "-XX:MaxGCPauseMillis=200",
                            "-XX:+UnlockExperimentalVMOptions",
                            "-XX:+AlwaysPreTouch",
                        ]
                    )

                if is_modpack:
                    jvm_args.append(f"-DLibLoader.modsFolder={game_dir / 'mods'}")

                log_cfg = (vjson.get("logging") or {}).get("client") or {}
                log_file_info = log_cfg.get("file") or {}
                log_file_id = log_file_info.get("id") or ""
                if log_file_id:
                    log_cfg_path = assets_dir / "log_configs" / log_file_id
                    if not log_cfg_path.exists() and log_file_info.get("url"):
                        try:
                            self._download_file(log_file_info["url"], log_cfg_path)
                        except Exception:
                            pass
                    if log_cfg_path.exists():
                        jvm_args.append(f"-Dlog4j.configurationFile={log_cfg_path}")

                extra_jvm = (self.config.get("customJvmArgs") or "").strip()
                if extra_jvm:
                    jvm_args.extend(extra_jvm.split())

                # Build Game args
                if vjson.get("arguments") and isinstance(vjson["arguments"].get("game"), list):
                    game_args = self._expand_args(vjson["arguments"]["game"], vars_map)
                elif vjson.get("minecraftArguments"):
                    raw_mc = vjson["minecraftArguments"]
                    for k, v in vars_map.items():
                        raw_mc = raw_mc.replace(f"${{{k}}}", v)
                    game_args = raw_mc.split()
                else:
                    game_args = []

                if self.config.get("fullscreen"):
                    game_args.append("--fullscreen")
                else:
                    w = int(self.config.get("windowWidth", 1280))
                    h = int(self.config.get("windowHeight", 720))
                    game_args.extend(["--width", str(w), "--height", str(h)])

                if server_ip:
                    game_args.extend(["--quickPlayMultiplayer", server_ip])

                main_class = vjson["mainClass"]
                cmd = [java_exe, *jvm_args, main_class, *game_args]

                on_progress(f"Запуск {version_id}...", 95)
                on_log(f"[NeoLauncher] Запуск Minecraft {version_id} под аккаунтом {creds['username']} ({creds['userType']})")
                on_log(f"[NeoLauncher] Рабочая папка: {game_dir}")

                creationflags = 0x08000000 if platform.system() == "Windows" else 0  # CREATE_NO_WINDOW
                proc = subprocess.Popen(
                    cmd,
                    cwd=str(game_dir),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=creationflags,
                )
                self.game_process = proc
                self.game_version_running = version_id
                self._last_launch_logs = []
                on_progress(f"Игра запущена ({version_id})", 100)

                if proc.stdout:
                    for line in proc.stdout:
                        clean_line = line.rstrip("\r\n")
                        self._last_launch_logs.append(clean_line)
                        if len(self._last_launch_logs) > 250:
                            self._last_launch_logs = self._last_launch_logs[-250:]
                        on_log(clean_line)

                code = proc.wait()
                self.game_process = None
                self.game_version_running = None
                on_log(f"[NeoLauncher] Процесс завершён с кодом {code}")
                on_exit(code)
            except Exception as exc:
                self.game_process = None
                self.game_version_running = None
                self._last_launch_logs.append(f"[NeoLauncher][ERROR] {exc}")
                on_log(f"[NeoLauncher][ERROR] {exc}")
                on_exit(-1)

        threading.Thread(target=worker, daemon=True).start()

    def kill_game(self) -> bool:
        if self.game_process and self.game_process.poll() is None:
            self.game_process.terminate()
            return True
        return False

    def clear_cache(self, launcher_cache_dir: Optional[Path] = None) -> dict[str, Any]:
        removed_bytes = 0
        removed_items = 0
        targets: list[Path] = []
        if launcher_cache_dir and launcher_cache_dir.exists():
            targets.append(launcher_cache_dir)
        for t in targets:
            for item in list(t.iterdir()):
                try:
                    if item.is_dir():
                        for f in item.rglob("*"):
                            if f.is_file():
                                removed_bytes += f.stat().st_size
                                removed_items += 1
                        shutil.rmtree(item, ignore_errors=True)
                    else:
                        removed_bytes += item.stat().st_size
                        removed_items += 1
                        item.unlink(missing_ok=True)
                except Exception:
                    pass
        # Clean stray .part files under libraries/assets
        for sub in ("libraries", "assets"):
            sub_dir = self.mc_dir / sub
            if sub_dir.exists():
                for part in sub_dir.rglob("*.part"):
                    try:
                        removed_bytes += part.stat().st_size
                        removed_items += 1
                        part.unlink(missing_ok=True)
                    except Exception:
                        pass
        return {
            "ok": True,
            "removedItems": removed_items,
            "freedMb": round(removed_bytes / (1024 * 1024), 2),
        }

    def analyze_crash(self, version_id: str, exit_code: int) -> dict[str, Any]:
        version_dir = self.mc_dir / "versions" / version_id
        search_roots = [version_dir, self.mc_dir]
        latest_report: Optional[Path] = None
        for root in search_roots:
            cr_dir = root / "crash-reports"
            if cr_dir.is_dir():
                reports = sorted(cr_dir.glob("crash-*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
                if reports:
                    latest_report = reports[0]
                    break

        latest_log: Optional[Path] = None
        for root in search_roots:
            cand = root / "logs" / "latest.log"
            if cand.is_file():
                latest_log = cand
                break

        content = ""
        source_path = ""
        if latest_report:
            try:
                content = latest_report.read_text(encoding="utf-8", errors="replace")
                source_path = str(latest_report)
            except Exception:
                pass
        if not content and latest_log:
            try:
                content = latest_log.read_text(encoding="utf-8", errors="replace")[-16000:]
                source_path = str(latest_log)
            except Exception:
                pass

        if not content and self._last_launch_logs:
            content = "\n".join(self._last_launch_logs)
            source_path = source_path or ""

        low = content.lower()
        title = f"Игра завершилась с ошибкой (код {exit_code})"
        summary = "Не удалось автоматически определить причину сбоя. Откройте лог для подробностей."
        hint = "Проверьте версию Java, выделенную память и совместимость установленных модов."

        if "outofmemoryerror" in low or "java heap space" in low:
            title = "Нехватка оперативной памяти (OutOfMemoryError)"
            summary = "JVM не хватило выделенной RAM для загрузки мира или модов."
            hint = "Увеличьте выделение RAM в настройках лаунчера или в свойствах профиля."
        elif "unsupportedclassversionerror" in low or "has been compiled by a more recent version of the java runtime" in low:
            title = "Несовместимая версия Java"
            summary = "Выбранная версия Java слишком старая для этой версии Minecraft или модов."
            hint = "Выберите или скачайте Java 21 (для MC 1.20.5+) / Java 17 (для MC 1.18–1.20.4) в настройках."
        elif "modresolutionexception" in low or "incompatible mods found" in low or "missing or unsupported mandatory dependencies" in low:
            title = "Конфликт или нехватка зависимостей модов"
            summary = "Один из модов требует другую библиотеку или несовместимую версию загрузчика."
            hint = "Проверьте список модов в профиле, обновите загрузчик или удалите конфликтующий мод."
        elif "classnotfoundexception" in low or "noclassdeffounderror" in low:
            title = "Отсутствует библиотека или класс"
            summary = "Не удалось найти нужный класс при запуске (часто из-за недокачанной библиотеки или мода)."
            hint = "Попробуйте запустить игру ещё раз — лаунчер проверит и докачает недостающие файлы."
        elif "mixin" in low and ("injection" in low or "apply failed" in low or "critical injection failure" in low):
            title = "Ошибка Mixin при загрузке модов"
            summary = "Два или более мода конфликтуют при модификации кода Minecraft."
            hint = "Отключите недавно добавленные моды или обновите их до последних версий."
        elif "glfw error" in low or "pixel format not accelerated" in low or "opengl" in low:
            title = "Ошибка видеодрайвера / OpenGL"
            summary = "Не удалось инициализировать графический контекст."
            hint = "Обновите драйверы видеокарты и проверьте, что игра запускается на дискретной GPU."

        excerpt = "\n".join(content.splitlines()[-35:]) if content else ""
        return {
            "ok": True,
            "exitCode": exit_code,
            "versionId": version_id,
            "title": title,
            "summary": summary,
            "hint": hint,
            "sourcePath": source_path,
            "excerpt": excerpt,
        }
