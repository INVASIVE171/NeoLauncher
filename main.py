from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path
from typing import Any

from ssl_helper import install_windows_ssl_certs

install_windows_ssl_certs()

from PySide6.QtCore import QObject, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QDesktopServices, QIcon
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow

from curseforge_service import (
    create_modded_profile,
    delete_version_profile,
    get_installed_cf_items,
    get_installed_modpacks,
    get_mod_files,
    get_release_mc_versions,
    install_curseforge_mod,
    install_curseforge_modpack,
    search_curseforge_mods,
    update_version_profile,
)
from java_service import install_adoptium_java
from launcher_core import LauncherEngine, get_system_ram_mb
from modrinth_service import get_modrinth_versions, install_modrinth_item, search_modrinth
from updater_service import (
    APP_VERSION,
    check_github_update,
    download_and_prepare_update,
    load_app_meta,
    normalize_github_repo,
)


if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    BASE_DIR = Path(sys._MEIPASS)  # type: ignore[attr-defined]
else:
    BASE_DIR = Path(__file__).resolve().parent


class LauncherBridge(QObject):
    progressUpdated = Signal(str, int)
    logReceived = Signal(str)
    gameExited = Signal(int)
    windowStateChanged = Signal(bool)
    cfSearchResult = Signal(str)
    cfFilesResult = Signal(str)
    cfMcVersionsResult = Signal(str)
    cfInstallProgress = Signal(str, int)
    cfProfileCreated = Signal(str)
    cfInstallFinished = Signal(str)
    cfModpackInstallFinished = Signal(str)
    versionUpdated = Signal(str)
    updateCheckResult = Signal(str)
    updateProgress = Signal(str, int)
    updateInstallResult = Signal(str)
    restartRequested = Signal(str, str)
    crashReportReady = Signal(str)
    javaInstallProgress = Signal(str, int)
    javaInstallFinished = Signal(str)
    mrSearchResult = Signal(str)
    mrVersionsResult = Signal(str)
    mrInstallFinished = Signal(str)

    def __init__(self, window: "LauncherWindow", engine: LauncherEngine) -> None:
        super().__init__(window)
        self.window = window
        self.engine = engine
        self.app_meta = load_app_meta(BASE_DIR)
        if not self.engine.config.get("githubRepo") and self.app_meta.get("githubRepo"):
            self.engine.save_config({"githubRepo": self.app_meta["githubRepo"]})
        self.progressUpdated.connect(self._handle_progress_on_main_thread)
        self.gameExited.connect(self._handle_exit_on_main_thread)
        self.restartRequested.connect(self._handle_restart_on_main_thread)

    @Slot(str, int)
    def _handle_progress_on_main_thread(self, _msg: str, pct: int) -> None:
        if pct >= 100:
            on_launch = self.engine.config.get("onLaunch", "keep")
            if on_launch == "minimize":
                self.window.showMinimized()
            elif on_launch == "hide":
                self.window.hide()

    @Slot(int)
    def _handle_exit_on_main_thread(self, _code: int) -> None:
        if not self.window.isVisible():
            self.window.showNormal()
            self.window.activateWindow()

    @Slot(str, str)
    def _handle_restart_on_main_thread(self, exe_path: str, arg_json: str) -> None:
        import subprocess
        if exe_path:
            args = json.loads(arg_json) if arg_json else []
            subprocess.Popen([exe_path, *args], cwd=str(BASE_DIR), close_fds=True)
        QApplication.quit()

    @Slot(result=str)
    def getInitialState(self) -> str:
        payload = {
            "config": self.engine.config,
            "accounts": self.engine.get_accounts(),
            "versions": self.engine.get_versions(),
            "systemRamMb": get_system_ram_mb(),
            "javaRuntimes": self.engine.get_java_runtimes(),
            "runningVersion": self.engine.game_version_running,
            "minecraftDir": str(self.engine.mc_dir),
            "appVersion": self.app_meta.get("version") or APP_VERSION,
        }
        return json.dumps(payload, ensure_ascii=False)

    @Slot(str, result=str)
    def saveConfig(self, raw_json: str) -> str:
        try:
            data = json.loads(raw_json)
            cfg = self.engine.save_config(data)
            return json.dumps({"ok": True, "config": cfg}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    @Slot(str, result=str)
    def toggleFavorite(self, version_id: str) -> str:
        favs = list(self.engine.config.get("favorites", []))
        if version_id in favs:
            favs.remove(version_id)
        else:
            favs.append(version_id)
        self.engine.save_config({"favorites": favs})
        return json.dumps({"ok": True, "versions": self.engine.get_versions()}, ensure_ascii=False)

    @Slot(str, result=str)
    def selectAccount(self, uuid_str: str) -> str:
        self.engine.save_config({"selectedAccountUuid": uuid_str})
        return json.dumps({"ok": True, "accounts": self.engine.get_accounts()}, ensure_ascii=False)

    @Slot(str, result=str)
    def addOfflineAccount(self, username: str) -> str:
        try:
            res = self.engine.add_offline_account(username)
            res["accounts"] = self.engine.get_accounts()
            return json.dumps(res, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    @Slot(str, result=str)
    def removeOfflineAccount(self, uid: str) -> str:
        res = self.engine.remove_offline_account(uid)
        res["accounts"] = self.engine.get_accounts()
        return json.dumps(res, ensure_ascii=False)

    @Slot(str, result=str)
    def getVersionContent(self, version_id: str) -> str:
        data = self.engine.get_version_content(version_id)
        return json.dumps(data, ensure_ascii=False)

    @Slot(str, str, result=str)
    def toggleMod(self, version_id: str, filename: str) -> str:
        res = self.engine.toggle_mod(version_id, filename)
        return json.dumps(res, ensure_ascii=False)

    @Slot()
    def getMcReleaseVersions(self) -> None:
        def worker() -> None:
            versions = get_release_mc_versions()
            self.cfMcVersionsResult.emit(json.dumps({"ok": True, "versions": versions}, ensure_ascii=False))

        threading.Thread(target=worker, daemon=True).start()

    @Slot(str, str, str, int, int, int)
    def searchCurseForge(
        self, query: str, mc_version: str, mod_loader: str, sort_field: int, index: int, class_id: int
    ) -> None:
        def worker() -> None:
            try:
                res = search_curseforge_mods(
                    query=query,
                    mc_version=mc_version,
                    mod_loader=mod_loader,
                    sort_field=sort_field or 2,
                    index=index or 0,
                    page_size=24,
                    class_id=class_id or 6,
                )
                self.cfSearchResult.emit(json.dumps({"ok": True, "classId": class_id or 6, **res}, ensure_ascii=False))
            except Exception as exc:
                self.cfSearchResult.emit(json.dumps({"ok": False, "classId": class_id or 6, "error": str(exc)}, ensure_ascii=False))

        threading.Thread(target=worker, daemon=True).start()

    @Slot(int, str, str, int)
    def getCurseForgeFiles(self, mod_id: int, mc_version: str, mod_loader: str, class_id: int) -> None:
        def worker() -> None:
            try:
                files = get_mod_files(
                    mod_id=mod_id,
                    mc_version=mc_version,
                    mod_loader=mod_loader,
                    page_size=25,
                    class_id=class_id or 6,
                )
                self.cfFilesResult.emit(json.dumps({"ok": True, "modId": mod_id, "classId": class_id or 6, "files": files}, ensure_ascii=False))
            except Exception as exc:
                self.cfFilesResult.emit(json.dumps({"ok": False, "modId": mod_id, "classId": class_id or 6, "error": str(exc)}, ensure_ascii=False))

        threading.Thread(target=worker, daemon=True).start()

    @Slot(str, str, str)
    def createModdedProfile(self, profile_name: str, mc_version: str, loader: str) -> None:
        def worker() -> None:
            try:
                def on_prog(msg: str, pct: int) -> None:
                    self.cfInstallProgress.emit(msg, pct)

                p_dir = create_modded_profile(
                    mc_dir=self.engine.mc_dir,
                    profile_name=profile_name,
                    mc_version=mc_version,
                    loader=loader,
                    on_progress=on_prog,
                )
                self.engine.save_config({"selectedVersion": p_dir.name})
                self.cfProfileCreated.emit(
                    json.dumps(
                        {
                            "ok": True,
                            "profileName": p_dir.name,
                            "versions": self.engine.get_versions(),
                        },
                        ensure_ascii=False,
                    )
                )
            except Exception as exc:
                self.cfProfileCreated.emit(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))

        threading.Thread(target=worker, daemon=True).start()

    @Slot(str, result=str)
    def getInstalledCurseForgeItems(self, profile_name: str) -> str:
        try:
            data = get_installed_cf_items(self.engine.mc_dir, profile_name)
            return json.dumps({"ok": True, "profileName": profile_name, **data}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    @Slot(str, int, int, str, str, bool, int)
    def installCurseForgeMod(
        self,
        profile_name: str,
        mod_id: int,
        file_id: int,
        mc_version: str,
        mod_loader: str,
        auto_create: bool,
        class_id: int,
    ) -> None:
        def worker() -> None:
            try:
                def on_prog(msg: str, pct: int) -> None:
                    self.cfInstallProgress.emit(msg, pct)

                res = install_curseforge_mod(
                    mc_dir=self.engine.mc_dir,
                    profile_name=profile_name,
                    mod_id=mod_id,
                    file_id=file_id if file_id > 0 else None,
                    mc_version=mc_version,
                    mod_loader=mod_loader,
                    auto_create=auto_create,
                    on_progress=on_prog,
                    class_id=class_id or 6,
                )
                self.engine.save_config({"selectedVersion": res["profileName"]})
                res["versions"] = self.engine.get_versions()
                res["installed"] = get_installed_cf_items(self.engine.mc_dir, res["profileName"])
                self.cfInstallFinished.emit(json.dumps(res, ensure_ascii=False))
            except Exception as exc:
                self.cfInstallFinished.emit(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))

        threading.Thread(target=worker, daemon=True).start()

    @Slot(result=str)
    def getInstalledModpacks(self) -> str:
        try:
            data = get_installed_modpacks(self.engine.mc_dir)
            return json.dumps({"ok": True, **data}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    @Slot(int, int, str, str, str)
    def installCurseForgeModpack(
        self,
        mod_id: int,
        file_id: int,
        profile_name: str,
        mc_version: str,
        mod_loader: str,
    ) -> None:
        def worker() -> None:
            try:
                def on_prog(msg: str, pct: int) -> None:
                    self.cfInstallProgress.emit(msg, pct)

                res = install_curseforge_modpack(
                    mc_dir=self.engine.mc_dir,
                    mod_id=mod_id,
                    file_id=file_id if file_id > 0 else None,
                    profile_name=profile_name,
                    mc_version=mc_version,
                    mod_loader=mod_loader,
                    on_progress=on_prog,
                )
                self.engine.save_config({"selectedVersion": res["profileName"]})
                res["versions"] = self.engine.get_versions()
                res["installedModpacks"] = get_installed_modpacks(self.engine.mc_dir)
                self.cfModpackInstallFinished.emit(json.dumps(res, ensure_ascii=False))
            except Exception as exc:
                self.cfModpackInstallFinished.emit(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))

        threading.Thread(target=worker, daemon=True).start()

    @Slot(str, str, bool, str, str, int)
    def updateVersionProfile(
        self,
        version_id: str,
        new_name: str,
        isolated: bool,
        new_loader: str,
        mc_version: str,
        custom_ram_mb: int,
    ) -> None:
        def worker() -> None:
            try:
                def on_prog(msg: str, pct: int) -> None:
                    self.cfInstallProgress.emit(msg, pct)

                res = update_version_profile(
                    mc_dir=self.engine.mc_dir,
                    version_id=version_id,
                    new_name=new_name,
                    isolated=isolated,
                    new_loader=new_loader,
                    mc_version=mc_version,
                    custom_ram_mb=custom_ram_mb,
                    on_progress=on_prog,
                )
                self.engine.save_config({"selectedVersion": res["profileName"]})
                res["versions"] = self.engine.get_versions()
                self.versionUpdated.emit(json.dumps(res, ensure_ascii=False))
            except Exception as exc:
                self.versionUpdated.emit(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))

        threading.Thread(target=worker, daemon=True).start()

    @Slot(str, result=str)
    def deleteVersionProfile(self, version_id: str) -> str:
        try:
            res = delete_version_profile(self.engine.mc_dir, version_id)
            res["versions"] = self.engine.get_versions()
            return json.dumps(res, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    @Slot(str, str, result=str)
    def pickAndAddContentFiles(self, version_id: str, kind: str) -> str:
        title_map = {
            "mods": "Выберите файлы модов (.jar)",
            "resourcepacks": "Выберите ресурспаки (.zip)",
            "shaderpacks": "Выберите шейдеры (.zip)",
        }
        filter_map = {
            "mods": "Minecraft Mods (*.jar);;All Files (*.*)",
            "resourcepacks": "Resource Packs (*.zip);;All Files (*.*)",
            "shaderpacks": "Shader Packs (*.zip);;All Files (*.*)",
        }
        files, _ = QFileDialog.getOpenFileNames(
            self.window,
            title_map.get(kind, "Выберите файлы"),
            str(Path.home() / "Downloads"),
            filter_map.get(kind, "All Files (*.*)"),
        )
        if not files:
            return json.dumps({"ok": False, "cancelled": True})
        res = self.engine.import_local_content(version_id, kind, files)
        res["versions"] = self.engine.get_versions()
        return json.dumps(res, ensure_ascii=False)

    @Slot(str, str, str, result=str)
    def deleteContentItem(self, version_id: str, kind: str, filename: str) -> str:
        res = self.engine.delete_content_item(version_id, kind, filename)
        res["versions"] = self.engine.get_versions()
        res["installed"] = get_installed_cf_items(self.engine.mc_dir, version_id)
        return json.dumps(res, ensure_ascii=False)

    @Slot(str, str, result=str)
    def launchGame(self, version_id: str, server_ip: str) -> str:
        try:
            self.engine.save_config({"selectedVersion": version_id})

            def on_progress(msg: str, pct: int) -> None:
                self.progressUpdated.emit(msg, pct)

            def on_log(line: str) -> None:
                self.logReceived.emit(line)

            def on_exit(code: int) -> None:
                self.gameExited.emit(code)
                if code != 0:
                    try:
                        report = self.engine.analyze_crash(version_id, code)
                        self.crashReportReady.emit(json.dumps(report, ensure_ascii=False))
                    except Exception:
                        pass

            self.engine.launch_version(
                version_id=version_id,
                on_progress=on_progress,
                on_log=on_log,
                on_exit=on_exit,
                server_ip=server_ip.strip() or None,
            )
            return json.dumps({"ok": True}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    @Slot(result=str)
    def killGame(self) -> str:
        return json.dumps({"ok": self.engine.kill_game()})

    @Slot(str)
    def openExternalUrl(self, url: str) -> None:
        raw = str(url or "").strip()
        if not raw:
            return
        parsed = QUrl(raw)
        if parsed.scheme().lower() in ("http", "https"):
            QDesktopServices.openUrl(parsed)

    @Slot(str)
    def checkForUpdates(self, repo_override: str) -> None:
        repo = normalize_github_repo(repo_override or str(self.engine.config.get("githubRepo") or ""))
        if repo_override.strip() and repo:
            self.engine.save_config({"githubRepo": repo})
        cur_ver = self.app_meta.get("version") or APP_VERSION

        def worker() -> None:
            res = check_github_update(repo, current_version=cur_ver)
            self.updateCheckResult.emit(json.dumps(res, ensure_ascii=False))

        threading.Thread(target=worker, daemon=True).start()

    @Slot(str, str)
    def installUpdate(self, download_url: str, download_kind: str) -> None:
        def worker() -> None:
            try:
                res = download_and_prepare_update(
                    download_url=download_url,
                    download_kind=download_kind,
                    app_dir=BASE_DIR,
                    on_progress=lambda m, p: self.updateProgress.emit(m, p),
                )
                self.updateInstallResult.emit(json.dumps(res, ensure_ascii=False))
                if res.get("exitNow"):
                    self.restartRequested.emit("", "")
                elif res.get("restartRequired"):
                    self.restartRequested.emit(
                        str(res.get("relaunchExe") or ""),
                        json.dumps(res.get("relaunchArgs") or []),
                    )
            except Exception as exc:
                self.updateInstallResult.emit(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))

        threading.Thread(target=worker, daemon=True).start()

    @Slot(str)
    def openFolder(self, path_str: str) -> None:
        target = Path(path_str) if path_str else self.engine.mc_dir
        if not target.exists():
            target = self.engine.mc_dir
        if target.is_file() and target.suffix.lower() not in (".log", ".txt"):
            target = target.parent
        try:
            os.startfile(str(target))  # type: ignore[attr-defined]
        except Exception:
            pass

    @Slot(result=str)
    def pickMinecraftDir(self) -> str:
        chosen = QFileDialog.getExistingDirectory(self.window, "Выберите папку .minecraft", str(self.engine.mc_dir))
        if chosen:
            self.engine.save_config({"minecraftDir": chosen})
            return json.dumps(
                {
                    "ok": True,
                    "path": chosen,
                    "versions": self.engine.get_versions(),
                    "accounts": self.engine.get_accounts(),
                },
                ensure_ascii=False,
            )
        return json.dumps({"ok": False})

    @Slot(result=str)
    def pickJavaExe(self) -> str:
        chosen, _ = QFileDialog.getOpenFileName(
            self.window,
            "Выберите java.exe / javaw.exe",
            str(self.engine.mc_dir / "runtime"),
            "Java Executable (java.exe javaw.exe)",
        )
        if chosen:
            self.engine.save_config({"customJavaPath": chosen})
            return json.dumps({"ok": True, "path": chosen}, ensure_ascii=False)
        return json.dumps({"ok": False})

    @Slot(result=str)
    def clearLauncherCache(self) -> str:
        try:
            cache_dir = BASE_DIR.parent / "cache"
            res = self.engine.clear_cache(launcher_cache_dir=cache_dir)
            return json.dumps(res, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    @Slot(int)
    def installJava(self, major_version: int) -> None:
        def worker() -> None:
            try:
                res = install_adoptium_java(
                    mc_dir=self.engine.mc_dir,
                    major_version=int(major_version),
                    on_progress=lambda m, p: self.javaInstallProgress.emit(m, p),
                )
                res["javaRuntimes"] = self.engine.get_java_runtimes()
                self.javaInstallFinished.emit(json.dumps(res, ensure_ascii=False))
            except Exception as exc:
                self.javaInstallFinished.emit(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))

        threading.Thread(target=worker, daemon=True).start()

    @Slot(str, str, str, str, int)
    def searchModrinth(
        self, query: str, mc_version: str, mod_loader: str, project_type: str, index: int
    ) -> None:
        def worker() -> None:
            try:
                res = search_modrinth(
                    query=query,
                    mc_version=mc_version,
                    mod_loader=mod_loader,
                    project_type=project_type or "mod",
                    index=index or 0,
                    limit=24,
                )
                self.mrSearchResult.emit(json.dumps({"projectType": project_type or "mod", **res}, ensure_ascii=False))
            except Exception as exc:
                self.mrSearchResult.emit(
                    json.dumps({"ok": False, "projectType": project_type or "mod", "error": str(exc)}, ensure_ascii=False)
                )

        threading.Thread(target=worker, daemon=True).start()

    @Slot(str, str, str, str)
    def getModrinthVersions(self, project_id: str, mc_version: str, mod_loader: str, project_type: str) -> None:
        def worker() -> None:
            try:
                versions = get_modrinth_versions(
                    project_id=project_id,
                    mc_version=mc_version,
                    mod_loader=mod_loader,
                    project_type=project_type or "mod",
                )
                self.mrVersionsResult.emit(
                    json.dumps({"ok": True, "projectId": project_id, "versions": versions}, ensure_ascii=False)
                )
            except Exception as exc:
                self.mrVersionsResult.emit(
                    json.dumps({"ok": False, "projectId": project_id, "error": str(exc)}, ensure_ascii=False)
                )

        threading.Thread(target=worker, daemon=True).start()

    @Slot(str, str, str, str, str, str)
    def installModrinthItem(
        self,
        profile_name: str,
        project_id: str,
        version_id: str,
        mc_version: str,
        mod_loader: str,
        project_type: str,
    ) -> None:
        def worker() -> None:
            try:
                res = install_modrinth_item(
                    mc_dir=self.engine.mc_dir,
                    profile_name=profile_name,
                    project_id=project_id,
                    version_id=version_id,
                    mc_version=mc_version,
                    mod_loader=mod_loader,
                    project_type=project_type or "mod",
                    on_progress=lambda m, p: self.cfInstallProgress.emit(m, p),
                )
                res["versions"] = self.engine.get_versions()
                self.mrInstallFinished.emit(json.dumps(res, ensure_ascii=False))
            except Exception as exc:
                self.mrInstallFinished.emit(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))

        threading.Thread(target=worker, daemon=True).start()

    @Slot()
    def startWindowDrag(self) -> None:
        wh = self.window.windowHandle()
        if wh is not None:
            wh.startSystemMove()

    @Slot()
    def minimizeWindow(self) -> None:
        self.window.showMinimized()

    @Slot()
    def toggleMaximizeWindow(self) -> None:
        if self.window.isMaximized():
            self.window.showNormal()
            self.windowStateChanged.emit(False)
        else:
            self.window.showMaximized()
            self.windowStateChanged.emit(True)

    @Slot()
    def closeWindow(self) -> None:
        self.window.close()


class LauncherWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.engine = LauncherEngine()

        self.setWindowTitle("NeoLauncher")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setMinimumSize(1020, 650)
        self.resize(1180, 740)

        icon_path = BASE_DIR / "assets" / "icon.svg"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.web = QWebEngineView(self)
        self.web.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.web.page().setBackgroundColor(QColor("#0B0D12"))

        settings = self.web.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, True)

        self.channel = QWebChannel(self.web.page())
        self.bridge = LauncherBridge(self, self.engine)
        self.channel.registerObject("launcher", self.bridge)
        self.web.page().setWebChannel(self.channel)

        ui_path = BASE_DIR / "ui" / "index.html"
        self.web.setUrl(QUrl.fromLocalFile(str(ui_path)))
        self.setCentralWidget(self.web)


def main() -> int:
    os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu-vsync")
    app = QApplication(sys.argv)
    app.setApplicationName("NeoLauncher")

    icon_path = BASE_DIR / "assets" / "icon.svg"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    win = LauncherWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
