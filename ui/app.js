let bridge = null;
const state = {
  config: {},
  accounts: [],
  versions: [],
  systemRamMb: 16384,
  javaRuntimes: [],
  runningVersion: null,
  selectedVersion: "",
  versionFilter: "all",
  versionSearch: "",
  activeView: "play",
  activeSubtab: "mods",
  currentContent: null,
  logs: [],
  isLaunching: false,
  mcReleaseVersions: ["1.21.4", "1.21.1", "1.21", "1.20.6", "1.20.4", "1.20.1", "1.19.2", "1.18.2", "1.16.5", "1.12.2"],
  cfMods: [],
  cfIndex: 0,
  cfClassId: 6,
  cfLoadedOnce: false,
  mpPacks: [],
  mpIndex: 0,
  mpLoadedOnce: false,
  installedModpacks: {},
  cfFilesMode: "mods",
  cfBusy: false,
  installQueue: [],
  activeInstall: null,
  editingVersionId: "",
  installedCf: { cfIds: [], cfFileIds: {}, modIds: [], fileTokens: [], items: [] },
  appVersion: "1.4.3",
  latestUpdate: null,
  updateManualTriggered: false,
};

const I18N = {
  ru: {
    noAdsBadge: "БЕЗ РЕКЛАМЫ • DARK EDITION",
    navPlay: "Играть",
    navVersions: "Сборки и версии",
    navCurseForge: "CurseForge Моды",
    navModpacks: "CurseForge Модпаки",
    navContent: "Моды и миры",
    navConsole: "Консоль",
    navSettings: "Настройки",
    openFolder: "Папка игры",
    statMods: "Моды",
    statWorlds: "Миры",
    statShaders: "Шейдеры",
    statRam: "Память",
    quickSelect: "Быстрый выбор версии",
    allVersions: "Все сборки →",
    savedServers: "Быстрый вход на сервер",
    fromServersDat: "из servers.dat",
    noServers: "Сохранённые серверы не найдены",
    versionsTitle: "Сборки и версии",
    versionsDesc: "Все установленные профили из .minecraft/versions",
    filterAll: "Все",
    filterModpacks: "Сборки",
    filterVanilla: "Ваниль и OptiFine",
    filterFav: "Избранные",
    createModpackBtn: "+ Создать сборку",
    cfTitle: "CurseForge — Установка модов",
    cfDesc: "Прямой поиск и установка модов с автоматическим созданием сборки",
    mpTitle: "CurseForge — Готовые модпаки",
    mpDesc: "Установка готовых сборок с загрузчиком, модами и конфигами в один клик",
    searchBtn: "Найти",
    cfMcVersion: "Версия Minecraft",
    cfLoader: "Загрузчик",
    cfSort: "Сортировка",
    cfTargetProfile: "Куда устанавливать",
    createProfileTitle: "Создать сборку с модами",
    openProfileFolder: "Открыть папку профиля",
    consoleTitle: "Консоль процесса",
    copy: "Копировать",
    clear: "Очистить",
    stopGame: "Завершить игру",
    settingsTitle: "Настройки лаунчера",
    settingsDesc: "Параметры JVM, интерфейса и путей игры",
    save: "Сохранить",
    perfSection: "Производительность и память",
    ramAlloc: "Выделенная RAM (Xmx)",
    gcPreset: "Сборщик мусора (GC)",
    extraJvm: "Дополнительные JVM-аргументы",
    windowSection: "Окно игры и поведение",
    width: "Ширина",
    height: "Высота",
    fullscreen: "Полноэкранный режим",
    onLaunch: "При запуске игры",
    pathsSection: "Пути и Java",
    mcPath: "Папка .minecraft",
    browse: "Обзор",
    customJava: "Свой путь к Java (опционально)",
    themeSection: "Внешний вид",
    themePresetLabel: "Цветовая тема",
    accentColor: "Акцентный цвет",
    cornerRadius: "Скругление",
    heroBannerStyle: "Фон баннера",
    compactModeLabel: "Компактные карточки",
    language: "Язык интерфейса",
    selectedVersion: "Выбранная версия",
    readyToLaunch: "Готов к запуску",
    playBtn: "ИГРАТЬ",
    runningBtn: "В ИГРЕ",
    accountsTitle: "Аккаунты",
    add: "Добавить",
  },
  en: {
    noAdsBadge: "AD-FREE • DARK EDITION",
    navPlay: "Play",
    navVersions: "Modpacks & Versions",
    navCurseForge: "CurseForge Mods",
    navModpacks: "CurseForge Modpacks",
    navContent: "Mods & Worlds",
    navConsole: "Console",
    navSettings: "Settings",
    openFolder: "Game Folder",
    statMods: "Mods",
    statWorlds: "Worlds",
    statShaders: "Shaders",
    statRam: "Memory",
    quickSelect: "Quick Select",
    allVersions: "All versions →",
    savedServers: "Quick Join Server",
    fromServersDat: "from servers.dat",
    noServers: "No saved servers found",
    versionsTitle: "Modpacks & Versions",
    versionsDesc: "All installed profiles from .minecraft/versions",
    filterAll: "All",
    filterModpacks: "Modpacks",
    filterVanilla: "Vanilla & OptiFine",
    filterFav: "Favorites",
    createModpackBtn: "+ Create Modpack",
    cfTitle: "CurseForge — Mod Installer",
    cfDesc: "Direct mod installation with automatic version & loader setup",
    mpTitle: "CurseForge — Modpacks",
    mpDesc: "One-click installation of complete CurseForge modpacks with loader, mods, and configs",
    searchBtn: "Search",
    cfMcVersion: "Minecraft Version",
    cfLoader: "Modloader",
    cfSort: "Sort by",
    cfTargetProfile: "Install Target",
    createProfileTitle: "Create Modded Profile",
    openProfileFolder: "Open Profile Folder",
    consoleTitle: "Game Console",
    copy: "Copy",
    clear: "Clear",
    stopGame: "Kill Game",
    settingsTitle: "Launcher Settings",
    settingsDesc: "JVM tuning, appearance, and paths",
    save: "Save",
    perfSection: "Performance & Memory",
    ramAlloc: "Allocated RAM (Xmx)",
    gcPreset: "Garbage Collector (GC)",
    extraJvm: "Extra JVM Arguments",
    windowSection: "Game Window & Behavior",
    width: "Width",
    height: "Height",
    fullscreen: "Fullscreen Mode",
    onLaunch: "On Game Launch",
    pathsSection: "Paths & Java",
    mcPath: ".minecraft Folder",
    browse: "Browse",
    customJava: "Custom Java Path (optional)",
    themeSection: "Appearance",
    themePresetLabel: "Color Theme",
    accentColor: "Accent Color",
    cornerRadius: "Corner Radius",
    heroBannerStyle: "Banner Style",
    compactModeLabel: "Compact Cards",
    language: "Interface Language",
    selectedVersion: "Selected Version",
    readyToLaunch: "Ready to launch",
    playBtn: "PLAY",
    runningBtn: "RUNNING",
    accountsTitle: "Accounts",
    add: "Add",
  },
};

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function ruPlural(n, one, few, many) {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return `${n} ${one}`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${n} ${few}`;
  return `${n} ${many}`;
}

function toast(msg, isError = false) {
  const wrap = document.getElementById("toastContainer");
  const el = document.createElement("div");
  el.className = `toast ${isError ? "error" : ""}`;
  el.textContent = msg;
  wrap.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

function applyTranslations() {
  const lang = state.config.language === "en" ? "en" : "ru";
  const dict = I18N[lang];
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (dict[key]) el.textContent = dict[key];
  });
}

function hexToRgb(hex) {
  const clean = String(hex || "#10b981").replace("#", "");
  const full = clean.length === 3 ? clean.split("").map((c) => c + c).join("") : clean;
  const num = parseInt(full, 16);
  if (Number.isNaN(num)) return [16, 185, 129];
  return [(num >> 16) & 255, (num >> 8) & 255, num & 255];
}

function applyTheme() {
  const root = document.documentElement;
  const theme = state.config.themePreset || "obsidian";
  const accent = state.config.accent || "emerald";
  const radius = state.config.borderRadius || "rounded";
  const hero = state.config.heroStyle || "aurora";
  const compact = Boolean(state.config.compactMode);

  root.setAttribute("data-theme", theme);
  root.setAttribute("data-accent", accent);
  root.setAttribute("data-radius", radius);
  root.setAttribute("data-hero", hero);
  root.setAttribute("data-compact", compact ? "true" : "false");

  const customWrap = document.querySelector(".custom-color-wrap");
  if (accent === "custom" && state.config.customAccent) {
    const hex = state.config.customAccent;
    const [r, g, b] = hexToRgb(hex);
    const r2 = Math.min(255, r + 28);
    const g2 = Math.min(255, g + 28);
    const b2 = Math.min(255, b + 40);
    root.style.setProperty("--accent", hex);
    root.style.setProperty("--accent-2", `rgb(${r2}, ${g2}, ${b2})`);
    root.style.setProperty("--accent-glow", `rgba(${r}, ${g}, ${b}, 0.28)`);
    if (customWrap) {
      customWrap.classList.add("active");
      customWrap.querySelector(".custom-color-btn").style.background = hex;
    }
  } else {
    root.style.removeProperty("--accent");
    root.style.removeProperty("--accent-2");
    root.style.removeProperty("--accent-glow");
    if (customWrap) {
      customWrap.classList.remove("active");
      customWrap.querySelector(".custom-color-btn").style.background = "";
    }
  }

  document.querySelectorAll(".swatch").forEach((b) => {
    b.classList.toggle("active", b.dataset.accent === accent);
  });
  document.querySelectorAll("#themePresetsGroup .theme-chip").forEach((b) => {
    b.classList.toggle("active", b.dataset.theme === theme);
  });
}

function getSelectedVersionObj() {
  return state.versions.find((v) => v.id === state.selectedVersion) || state.versions[0] || null;
}

function switchView(viewName) {
  state.activeView = viewName;
  document.querySelectorAll(".nav-item").forEach((n) => {
    n.classList.toggle("active", n.dataset.view === viewName);
  });
  document.querySelectorAll(".view").forEach((v) => {
    v.classList.toggle("active", v.id === `view-${viewName}`);
  });
  if (viewName === "content") {
    loadSelectedContent();
  }
  if (viewName === "curseforge") {
    populateCfTargetSelect();
    refreshInstalledCfState(() => {
      if (!state.cfLoadedOnce) {
        state.cfLoadedOnce = true;
        bridge?.getMcReleaseVersions();
        runCfSearch(0);
      } else {
        renderCfModsGrid();
      }
    });
  }
  if (viewName === "modpacks") {
    refreshInstalledModpacks(() => {
      if (!state.mpLoadedOnce) {
        state.mpLoadedOnce = true;
        bridge?.getMcReleaseVersions();
        runModpackSearch(0);
      } else {
        renderModpacksGrid();
      }
    });
  }
}

function _setAvatarContent(el, username) {
  if (!el) return;
  const name = String(username || "Player").trim();
  const initials = esc(name.slice(0, 2).toUpperCase());
  const headUrl = `https://minotar.net/helm/${encodeURIComponent(name)}/64.png`;
  el.innerHTML = `<img class="avatar-img" src="${headUrl}" alt="${initials}" onerror="this.parentElement.textContent='${initials}'" />`;
}

function renderAccountSidebar() {
  const acc = state.accounts.find((a) => a.selected) || state.accounts[0];
  const nameEl = document.getElementById("sidebarUsername");
  const typeEl = document.getElementById("sidebarAccountType");
  const avEl = document.getElementById("sidebarAvatar");
  if (!acc) {
    nameEl.textContent = "Player";
    typeEl.textContent = "Offline";
    _setAvatarContent(avEl, "Player");
    return;
  }
  nameEl.textContent = acc.displayName;
  typeEl.textContent = acc.type === "microsoft" ? "Microsoft • Лицензия" : "Offline / Free";
  _setAvatarContent(avEl, acc.displayName);
}

function renderHeroAndDock() {
  const ver = getSelectedVersionObj();
  const ramGb = ((state.config.ramMb || 4096) / 1024).toFixed(1);
  document.getElementById("heroStatRam").textContent = `${ramGb} GB`;

  const playBtn = document.getElementById("playButton");
  const playText = document.getElementById("playButtonText");
  const lang = state.config.language === "en" ? "en" : "ru";

  if (state.runningVersion) {
    playBtn.disabled = true;
    playText.textContent = I18N[lang].runningBtn;
  } else {
    playBtn.disabled = !ver || state.isLaunching;
    playText.textContent = I18N[lang].playBtn;
  }

  if (!ver) {
    document.getElementById("heroVersionTitle").textContent = "Версии не найдены";
    document.getElementById("dockVersionName").textContent = "—";
    return;
  }

  state.selectedVersion = ver.id;
  document.getElementById("heroVersionTitle").textContent = ver.id;
  document.getElementById("heroLoaderPill").textContent = ver.loader;
  document.getElementById("heroMcVerPill").textContent = `MC ${ver.baseVersion}`;
  document.getElementById("heroJavaPill").textContent = `Java ${ver.javaMajor}`;
  document.getElementById("heroSubtitle").textContent = ver.isModpack
    ? `Изолированная сборка • ${ruPlural(ver.modCount, "мод", "мода", "модов")} • Без рекламы и телеметрии`
    : `Профиль ${ver.loader} (${ver.baseVersion}) • Чистый запуск`;

  document.getElementById("heroStatMods").textContent = ver.modCount;
  document.getElementById("heroStatWorlds").textContent = ver.saveCount;
  document.getElementById("heroStatShaders").textContent = ver.shaderCount;

  document.getElementById("dockVersionName").textContent = ver.id;
  document.getElementById("dockIcon").textContent = ver.loader.slice(0, 2).toUpperCase();

  // Quick versions row
  const qRow = document.getElementById("quickVersionsRow");
  qRow.innerHTML = "";
  state.versions.slice(0, 6).forEach((v) => {
    const btn = document.createElement("button");
    btn.className = `quick-ver-card ${v.id === ver.id ? "selected" : ""}`;
    btn.innerHTML = `
      <div class="quick-ver-name">${esc(v.id)}</div>
      <div class="quick-ver-meta">${esc(v.loader)} • ${esc(v.baseVersion)}</div>
    `;
    btn.onclick = () => selectVersion(v.id);
    qRow.appendChild(btn);
  });

  loadQuickServers(ver.id);
}

function loadQuickServers(versionId) {
  if (!bridge || !versionId) return;
  bridge.getVersionContent(versionId, (raw) => {
    const data = JSON.parse(raw);
    const list = document.getElementById("quickServersList");
    if (!data.servers || data.servers.length === 0) {
      list.innerHTML = `<div class="empty-hint">${I18N[state.config.language === "en" ? "en" : "ru"].noServers}</div>`;
      return;
    }
    list.innerHTML = "";
    data.servers.slice(0, 4).forEach((srv) => {
      const row = document.createElement("div");
      row.className = "server-row";
      row.innerHTML = `
        <div>
          <div class="server-name">${esc(srv.name)}</div>
          <div class="server-ip">${esc(srv.ip)}</div>
        </div>
        <button class="primary-btn">Войти</button>
      `;
      row.querySelector("button").onclick = () => startLaunch(versionId, srv.ip);
      list.appendChild(row);
    });
  });
}

function renderVersionsGrid() {
  document.getElementById("versionsCountBadge").textContent = state.versions.length;
  const grid = document.getElementById("versionsGrid");
  const q = state.versionSearch.trim().toLowerCase();

  const filtered = state.versions.filter((v) => {
    if (state.versionFilter === "modpack" && !v.isModpack) return false;
    if (state.versionFilter === "vanilla" && v.isModpack) return false;
    if (state.versionFilter === "favorite" && !v.favorite) return false;
    if (q && !v.id.toLowerCase().includes(q) && !v.baseVersion.toLowerCase().includes(q) && !v.loader.toLowerCase().includes(q)) {
      return false;
    }
    return true;
  });

  grid.innerHTML = "";
  if (filtered.length === 0) {
    grid.innerHTML = `<div class="empty-hint">Ничего не найдено</div>`;
    return;
  }

  filtered.forEach((v) => {
    const card = document.createElement("div");
    card.className = `ver-card ${v.id === state.selectedVersion ? "selected" : ""}`;
    card.innerHTML = `
      <div class="ver-card-top">
        <div>
          <div class="ver-title">${esc(v.id)}</div>
          <div class="ver-sub">${esc(v.loader)} • MC ${esc(v.baseVersion)}</div>
        </div>
        <button class="fav-btn ${v.favorite ? "active" : ""}" title="В избранное">★</button>
      </div>
      <div class="ver-tags">
        <span class="ver-tag">Java ${v.javaMajor}</span>
        ${v.isModpack ? `<span class="ver-tag">${ruPlural(v.modCount, "мод", "мода", "модов")}</span>` : ""}
        <span class="ver-tag">${ruPlural(v.saveCount, "мир", "мира", "миров")}</span>
      </div>
      <div class="ver-actions">
        <button class="ghost-btn" data-act="edit" title="Редактировать версию">✎</button>
        <button class="ghost-btn" style="flex:1" data-act="select">${v.id === state.selectedVersion ? "Выбрано" : "Выбрать"}</button>
        <button class="primary-btn" data-act="play">Играть</button>
      </div>
    `;
    card.querySelector(".fav-btn").onclick = () => {
      bridge.toggleFavorite(v.id, (raw) => {
        const res = JSON.parse(raw);
        state.versions = res.versions;
        renderVersionsGrid();
        renderHeroAndDock();
      });
    };
    card.querySelector('[data-act="edit"]').onclick = () => openEditVersionModal(v.id);
    card.querySelector('[data-act="select"]').onclick = () => selectVersion(v.id);
    card.querySelector('[data-act="play"]').onclick = () => {
      selectVersion(v.id);
      startLaunch(v.id, "");
    };
    grid.appendChild(card);
  });
}

function selectVersion(versionId) {
  state.selectedVersion = versionId;
  state.config.selectedVersion = versionId;
  bridge?.saveConfig(JSON.stringify({ selectedVersion: versionId }));
  renderHeroAndDock();
  renderVersionsGrid();
}

function populateContentVersionSelect() {
  const sel = document.getElementById("contentVersionSelect");
  if (!sel) return;
  sel.innerHTML = state.versions
    .map((v) => `<option value="${esc(v.id)}">${esc(v.id)} (${esc(v.loader)})</option>`)
    .join("");
  if (state.selectedVersion) sel.value = state.selectedVersion;
}

function loadSelectedContent() {
  populateContentVersionSelect();
  const ver = getSelectedVersionObj();
  if (!ver || !bridge) return;
  document.getElementById("contentViewTitle").textContent = `Контент: ${ver.id}`;
  document.getElementById("contentViewPath").textContent = ver.gameDir;

  bridge.getVersionContent(ver.id, (raw) => {
    state.currentContent = JSON.parse(raw);
    document.getElementById("tabCountMods").textContent = state.currentContent.mods.length;
    document.getElementById("tabCountRps").textContent = state.currentContent.resourcepacks.length;
    document.getElementById("tabCountShaders").textContent = state.currentContent.shaderpacks.length;
    document.getElementById("tabCountSaves").textContent = state.currentContent.saves.length;
    document.getElementById("tabCountServers").textContent = state.currentContent.servers.length;
    renderContentSubtab();
  });
}

function renderContentSubtab() {
  const box = document.getElementById("contentListContainer");
  const addActions = document.getElementById("contentAddActions");
  const c = state.currentContent;
  if (!c) return;
  box.innerHTML = "";

  const isManageable = ["mods", "resourcepacks", "shaderpacks"].includes(state.activeSubtab);
  addActions.classList.toggle("hidden", !isManageable);

  if (state.activeSubtab === "mods") {
    if (c.mods.length === 0) {
      box.innerHTML = `<div class="empty-hint">В папке mods нет модов. Нажмите «+ Из CurseForge» или «+ С ПК».</div>`;
      return;
    }
    c.mods.forEach((m) => {
      const row = document.createElement("div");
      row.className = `content-row ${m.enabled ? "" : "disabled"}`;
      row.innerHTML = `
        <div class="content-main">
          <div class="content-name">${esc(m.name)}</div>
          <div class="content-meta">${m.sizeKb} KB • ${m.enabled ? "Активен" : "Отключён"}</div>
        </div>
        <div class="row-actions">
          <label class="toggle-row">
            <input type="checkbox" ${m.enabled ? "checked" : ""} />
            <span class="switch"></span>
          </label>
          <button class="ghost-btn icon-trash" title="Удалить">✕</button>
        </div>
      `;
      row.querySelector("input").onchange = () => {
        bridge.toggleMod(c.versionId, m.filename, (raw) => {
          const res = JSON.parse(raw);
          if (res.ok) loadSelectedContent();
          else toast(res.error || "Ошибка переключения мода", true);
        });
      };
      row.querySelector(".icon-trash").onclick = () => {
        bridge.deleteContentItem(c.versionId, "mods", m.filename, (raw) => {
          const res = JSON.parse(raw);
          if (res.ok) {
            state.versions = res.versions || state.versions;
            if (res.installed) applyInstalledCfPayload(res.installed);
            renderVersionsGrid();
            renderHeroAndDock();
            loadSelectedContent();
          }
        });
      };
      box.appendChild(row);
    });
  } else if (state.activeSubtab === "resourcepacks" || state.activeSubtab === "shaderpacks") {
    const kind = state.activeSubtab;
    const list = kind === "resourcepacks" ? c.resourcepacks : c.shaderpacks;
    const emptyLabel = kind === "resourcepacks" ? "Ресурспаки не установлены" : "Шейдеры не установлены";
    if (list.length === 0) {
      box.innerHTML = `<div class="empty-hint">${emptyLabel}. Нажмите «+ Из CurseForge» или «+ С ПК».</div>`;
      return;
    }
    list.forEach((p) => {
      const row = document.createElement("div");
      row.className = "content-row";
      row.innerHTML = `
        <div class="content-main">
          <div class="content-name">${esc(p.name)}</div>
          <div class="content-meta">${p.sizeKb ? `${p.sizeKb} KB` : "Папка"}</div>
        </div>
        <div class="row-actions">
          <button class="ghost-btn icon-trash" title="Удалить">✕</button>
        </div>
      `;
      row.querySelector(".icon-trash").onclick = () => {
        bridge.deleteContentItem(c.versionId, kind, p.filename || p.name, (raw) => {
          const res = JSON.parse(raw);
          if (res.ok) {
            state.versions = res.versions || state.versions;
            if (res.installed) applyInstalledCfPayload(res.installed);
            renderVersionsGrid();
            renderHeroAndDock();
            loadSelectedContent();
          }
        });
      };
      box.appendChild(row);
    });
  } else if (state.activeSubtab === "saves") {
    if (c.saves.length === 0) {
      box.innerHTML = `<div class="empty-hint">Сохранённые миры отсутствуют</div>`;
      return;
    }
    c.saves.forEach((s) => {
      const row = document.createElement("div");
      row.className = "content-row";
      row.innerHTML = `
        <div class="content-main">
          <div class="content-name">${esc(s.name)}</div>
          <div class="content-meta">${esc(s.path)}</div>
        </div>
        <button class="ghost-btn">Открыть</button>
      `;
      row.querySelector("button").onclick = () => bridge.openFolder(s.path);
      box.appendChild(row);
    });
  } else if (state.activeSubtab === "servers") {
    if (c.servers.length === 0) {
      box.innerHTML = `<div class="empty-hint">Серверы не найдены</div>`;
      return;
    }
    c.servers.forEach((s) => {
      const row = document.createElement("div");
      row.className = "content-row";
      row.innerHTML = `
        <div class="content-main">
          <div class="content-name">${esc(s.name)}</div>
          <div class="content-meta">${esc(s.ip)}</div>
        </div>
        <button class="primary-btn">Подключиться</button>
      `;
      row.querySelector("button").onclick = () => startLaunch(c.versionId, s.ip);
      box.appendChild(row);
    });
  }
}

function appendLog(line) {
  state.logs.push(line);
  if (state.logs.length > 1500) state.logs.shift();
  renderLogs();
}

function renderLogs() {
  const term = document.getElementById("terminalOutput");
  const filter = document.getElementById("consoleFilterInput").value.trim().toLowerCase();
  const frag = document.createDocumentFragment();
  const lines = filter ? state.logs.filter((l) => l.toLowerCase().includes(filter)) : state.logs;

  lines.slice(-400).forEach((l) => {
    const div = document.createElement("div");
    let cls = "log-info";
    if (l.includes("[ERROR]") || l.includes("Exception") || l.includes("FATAL")) cls = "log-err";
    else if (l.includes("[WARN]") || l.includes("WARN")) cls = "log-warn";
    else if (l.startsWith("[NeoLauncher]") || l.startsWith("[TL Neo]")) cls = "log-neo";
    div.className = `log-line ${cls}`;
    div.textContent = l;
    frag.appendChild(div);
  });

  term.innerHTML = "";
  term.appendChild(frag);
  term.scrollTop = term.scrollHeight;
}

function populateSettings() {
  const cfg = state.config;
  const maxRam = Math.max(4096, Math.floor((state.systemRamMb - 1024) / 256) * 256);
  const slider = document.getElementById("ramSlider");
  slider.max = String(maxRam);
  slider.value = String(Math.min(maxRam, cfg.ramMb || 4096));
  document.getElementById("ramReadout").textContent = `${slider.value} MB (${(Number(slider.value) / 1024).toFixed(1)} GB)`;
  document.getElementById("sysRamHint").textContent = `Всего в системе: ${(state.systemRamMb / 1024).toFixed(1)} GB`;

  document.querySelectorAll("#gcPresetGroup .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.gc === (cfg.gcPreset || "zgc"));
  });

  document.getElementById("customJvmInput").value = cfg.customJvmArgs || "";
  document.getElementById("winWidthInput").value = cfg.windowWidth || 1280;
  document.getElementById("winHeightInput").value = cfg.windowHeight || 720;
  document.getElementById("fullscreenCheck").checked = Boolean(cfg.fullscreen);
  document.getElementById("onLaunchSelect").value = cfg.onLaunch || "keep";
  document.getElementById("mcPathInput").value = cfg.minecraftDir || "";
  document.getElementById("javaPathInput").value = cfg.customJavaPath || "";
  document.getElementById("langSelect").value = cfg.language || "ru";
  document.getElementById("customAccentPicker").value = cfg.customAccent || "#10b981";
  document.getElementById("borderRadiusSelect").value = cfg.borderRadius || "rounded";
  document.getElementById("heroStyleSelect").value = cfg.heroStyle || "aurora";
  document.getElementById("compactModeCheck").checked = Boolean(cfg.compactMode);
  document.getElementById("githubRepoInput").value = cfg.githubRepo || "";
  document.getElementById("checkUpdatesCheck").checked = cfg.checkUpdatesOnStart !== false;
  document.getElementById("mcDirShort").textContent = cfg.minecraftDir || ".minecraft";
  document.getElementById("appVersionTag").textContent = `NeoLauncher v${state.appVersion}`;
}

function renderAccountsModal() {
  const list = document.getElementById("accountsList");
  list.innerHTML = "";
  state.accounts.forEach((acc) => {
    const row = document.createElement("div");
    row.className = `account-row ${acc.selected ? "selected" : ""}`;
    row.innerHTML = `
      <div class="avatar-box" data-avatar="${esc(acc.displayName)}">${esc(acc.displayName.slice(0, 2).toUpperCase())}</div>
      <div class="account-info">
        <div class="account-name">${esc(acc.displayName)}</div>
        <div class="account-type">${acc.type === "microsoft" ? "Microsoft" : "Offline"} • ${esc(acc.source)}</div>
      </div>
      ${acc.source === "neo" ? `<button class="ghost-btn" data-del="${esc(acc.uuid)}">✕</button>` : ""}
    `;
    _setAvatarContent(row.querySelector(".avatar-box"), acc.displayName);
    row.onclick = (e) => {
      if (e.target.dataset.del) {
        bridge.removeOfflineAccount(e.target.dataset.del, (raw) => {
          const res = JSON.parse(raw);
          state.accounts = res.accounts;
          renderAccountSidebar();
          renderAccountsModal();
        });
        return;
      }
      bridge.selectAccount(acc.uuid, (raw) => {
        const res = JSON.parse(raw);
        state.accounts = res.accounts;
        renderAccountSidebar();
        renderAccountsModal();
        document.getElementById("accountModal").classList.add("hidden");
      });
    };
    list.appendChild(row);
  });
}

function formatDownloads(num) {
  if (!num) return "0";
  if (num >= 1_000_000) return `${(num / 1_000_000).toFixed(1)}M`;
  if (num >= 1_000) return `${(num / 1_000).toFixed(1)}K`;
  return String(num);
}

function _ensureSelectOption(sel, value) {
  if (!sel || !value) return;
  if (!Array.from(sel.options).some((o) => o.value === value)) {
    const opt = document.createElement("option");
    opt.value = value;
    opt.textContent = value;
    sel.prepend(opt);
  }
  sel.value = value;
}

function syncCfFiltersFromTarget(verObj) {
  if (!verObj) return;
  const mcSel = document.getElementById("cfMcVersionSelect");
  const loaderSel = document.getElementById("cfLoaderSelect");
  if (verObj.baseVersion) _ensureSelectOption(mcSel, verObj.baseVersion);
  const l = (verObj.loader || "").toLowerCase();
  if (loaderSel && ["fabric", "quilt", "neoforge", "forge"].includes(l)) {
    loaderSel.value = l;
  }
}

function _queueKey(source, modId, fileId, profileName) {
  return `${source}:${modId}:${fileId || 0}:${profileName}`;
}

function _getQueueStateForMod(source, modId, profileName) {
  if (
    state.activeInstall &&
    state.activeInstall.source === source &&
    String(state.activeInstall.modId) === String(modId) &&
    state.activeInstall.profileName === profileName
  ) {
    return { status: "active", pos: 0 };
  }
  const idx = state.installQueue.findIndex(
    (q) => q.source === source && String(q.modId) === String(modId) && q.profileName === profileName
  );
  if (idx >= 0) return { status: "queued", pos: idx + 1 };
  return { status: "idle", pos: 0 };
}

function renderQueueBar() {
  const bar = document.getElementById("cfQueueBar");
  const titleEl = document.getElementById("cfQueueTitle");
  const itemsEl = document.getElementById("cfQueueItems");
  if (!bar || !titleEl || !itemsEl) return;

  const total = (state.activeInstall ? 1 : 0) + state.installQueue.length;
  if (!total) {
    bar.classList.add("hidden");
    itemsEl.innerHTML = "";
    return;
  }
  bar.classList.remove("hidden");
  titleEl.textContent = state.installQueue.length
    ? `Установка: 1 активная • в очереди: ${state.installQueue.length}`
    : "Установка мода...";

  const chips = [];
  if (state.activeInstall) {
    chips.push(`<span class="queue-chip active">⏳ ${esc(state.activeInstall.name)} (${esc(state.activeInstall.profileName)})</span>`);
  }
  state.installQueue.forEach((q, i) => {
    chips.push(`<span class="queue-chip">#${i + 1} ${esc(q.name)}</span>`);
  });
  itemsEl.innerHTML = chips.join("");
}

function processNextInQueue() {
  if (state.activeInstall || !state.installQueue.length || !bridge) {
    renderQueueBar();
    return;
  }
  const next = state.installQueue.shift();
  state.activeInstall = next;
  state.cfBusy = true;
  document.getElementById("progressText").textContent = `Установка ${next.name} → ${next.profileName}...`;
  renderQueueBar();
  renderCfModsGrid();

  if (next.source === "modrinth" && bridge.installModrinthItem) {
    bridge.installModrinthItem(
      next.profileName,
      String(next.modId),
      next.fileId ? String(next.fileId) : "",
      next.mcVer,
      next.loader,
      next.mrType || _cfClassToMrType(next.classId || 6)
    );
  } else {
    bridge.installCurseForgeMod(
      next.profileName,
      Number(next.modId),
      Number(next.fileId || 0),
      next.mcVer,
      next.loader,
      Boolean(next.autoCreate),
      Number(next.classId || 6)
    );
  }
}

function enqueueModInstall(item) {
  const key = _queueKey(item.source, item.modId, item.fileId, item.profileName);
  const existsActive =
    state.activeInstall &&
    _queueKey(
      state.activeInstall.source,
      state.activeInstall.modId,
      state.activeInstall.fileId,
      state.activeInstall.profileName
    ) === key;
  const existsQueued = state.installQueue.some(
    (q) => _queueKey(q.source, q.modId, q.fileId, q.profileName) === key
  );
  if (existsActive || existsQueued) {
    toast(`«${item.name}» уже в очереди`);
    return;
  }
  state.installQueue.push(item);
  if (state.activeInstall) {
    toast(`Добавлено в очередь (#${state.installQueue.length}): ${item.name}`);
  }
  renderQueueBar();
  renderCfModsGrid();
  processNextInQueue();
}

function populateMcVersionDropdowns() {
  const installedBase = state.versions.map((v) => v.baseVersion).filter(Boolean);
  const all = Array.from(new Set([...state.mcReleaseVersions, ...installedBase]));

  const cfSel = document.getElementById("cfMcVersionSelect");
  const curCf = cfSel.value || "1.21.1";
  cfSel.innerHTML = all.map((v) => `<option value="${esc(v)}">${esc(v)}</option>`).join("");
  if (all.includes(curCf)) cfSel.value = curCf;

  // Always keep MC version & loader synced with selected target profile
  const targetVal = document.getElementById("cfTargetSelect")?.value;
  if (targetVal && targetVal !== "__auto__") {
    const targetVer = state.versions.find((v) => v.id === targetVal);
    if (targetVer) syncCfFiltersFromTarget(targetVer);
  }

  const npSel = document.getElementById("newProfileMcSelect");
  const curNp = npSel.value || "1.21.1";
  npSel.innerHTML = all.map((v) => `<option value="${esc(v)}">${esc(v)}</option>`).join("");
  if (all.includes(curNp)) npSel.value = curNp;

  const evSel = document.getElementById("editVerMcSelect");
  if (evSel) {
    const curEv = evSel.value || "1.21.1";
    evSel.innerHTML = all.map((v) => `<option value="${esc(v)}">${esc(v)}</option>`).join("");
    if (all.includes(curEv)) evSel.value = curEv;
  }

  const mpSel = document.getElementById("mpMcVersionSelect");
  if (mpSel) {
    const curMp = mpSel.value || "";
    mpSel.innerHTML = `<option value="">Любая версия</option>` + all.map((v) => `<option value="${esc(v)}">${esc(v)}</option>`).join("");
    mpSel.value = curMp === "" || all.includes(curMp) ? curMp : "";
  }
}

function applyInstalledCfPayload(data) {
  state.installedCf = {
    cfIds: Array.isArray(data?.cfIds) ? data.cfIds.map(Number) : [],
    cfFileIds: data?.cfFileIds || {},
    modIds: Array.isArray(data?.modIds) ? data.modIds : [],
    fileTokens: Array.isArray(data?.fileTokens) ? data.fileTokens : [],
    items: Array.isArray(data?.items) ? data.items : [],
  };
  const countEl = document.getElementById("cfInstalledCount");
  if (countEl) {
    const t = resolveInstallTarget();
    const ver = state.versions.find((v) => v.id === t.profileName);
    const count = ver
      ? state.cfClassId === 12
        ? ver.resourcePackCount
        : state.cfClassId === 6552
        ? ver.shaderCount
        : ver.modCount
      : state.installedCf.cfIds.length;
    countEl.textContent = String(count || 0);
  }
}

function refreshInstalledCfState(cb) {
  if (!bridge) return;
  const t = resolveInstallTarget();
  bridge.getInstalledCurseForgeItems(t.profileName, (raw) => {
    try {
      const res = JSON.parse(raw);
      if (res.ok) applyInstalledCfPayload(res);
    } catch {}
    if (cb) cb();
  });
}

function isModInstalledInTarget(modObj) {
  if (!modObj) return false;
  if (state.installedCf.cfIds.includes(Number(modObj.id))) return true;
  const slugNorm = String(modObj.slug || "").toLowerCase().replace(/[^a-z0-9]/g, "");
  if (!slugNorm || slugNorm.length < 3) return false;
  if (state.installedCf.modIds.some((mid) => mid.replace(/[^a-z0-9]/g, "") === slugNorm)) {
    return true;
  }
  if (slugNorm.length >= 5 && state.installedCf.fileTokens.some((tok) => tok.startsWith(slugNorm) || tok.includes(slugNorm))) {
    return true;
  }
  return false;
}

function populateCfTargetSelect() {
  const sel = document.getElementById("cfTargetSelect");
  const prev = sel.value || "";
  let html = `<option value="__auto__">Авто: создать / использовать сборку</option>`;
  state.versions.forEach((v) => {
    html += `<option value="${esc(v.id)}">${esc(v.id)} (${esc(v.loader)} ${esc(v.baseVersion)})</option>`;
  });
  sel.innerHTML = html;
  if (prev && (prev === "__auto__" || state.versions.some((v) => v.id === prev))) {
    sel.value = prev;
    if (prev !== "__auto__") {
      syncCfFiltersFromTarget(state.versions.find((v) => v.id === prev));
    }
  } else {
    const curVer = getSelectedVersionObj();
    sel.value = curVer ? curVer.id : "__auto__";
    if (curVer) {
      syncCfFiltersFromTarget(curVer);
    }
  }
}

function jumpToCurseForgeFor(versionId, classId = 6) {
  const verObj = state.versions.find((v) => v.id === versionId);
  state.cfClassId = classId;
  document.querySelectorAll("#cfCategoryTabs .filter-pill").forEach((p) => {
    p.classList.toggle("active", Number(p.dataset.classid) === classId);
  });
  document.getElementById("cfLoaderSelect").disabled = classId !== 6;
  populateCfTargetSelect();
  if (verObj) {
    document.getElementById("cfTargetSelect").value = verObj.id;
    if (verObj.baseVersion) document.getElementById("cfMcVersionSelect").value = verObj.baseVersion;
    const l = (verObj.loader || "").toLowerCase();
    if (["fabric", "quilt", "neoforge", "forge"].includes(l)) {
      document.getElementById("cfLoaderSelect").value = l;
    }
  }
  state.cfLoadedOnce = true;
  switchView("curseforge");
  runCfSearch(0);
}

function openEditVersionModal(versionId) {
  const v = state.versions.find((x) => x.id === versionId);
  if (!v) return;
  state.editingVersionId = v.id;
  populateMcVersionDropdowns();

  document.getElementById("editVersionTitle").textContent = `Редактировать: ${v.id}`;
  document.getElementById("editVerNameInput").value = v.id;
  const mcSel = document.getElementById("editVerMcSelect");
  if (!Array.from(mcSel.options).some((o) => o.value === v.baseVersion)) {
    const opt = document.createElement("option");
    opt.value = v.baseVersion;
    opt.textContent = v.baseVersion;
    mcSel.prepend(opt);
  }
  mcSel.value = v.baseVersion;

  const l = (v.loader || "vanilla").toLowerCase();
  document.querySelectorAll("#editVerLoaderGroup .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.loader === l);
  });

  document.getElementById("editVerIsolatedCheck").checked = Boolean(v.isModpack);
  document.getElementById("editVerRamInput").value = v.customRamMb || 0;
  document.getElementById("editVersionModal").classList.remove("hidden");
}

function resolveInstallTarget() {
  const targetSel = document.getElementById("cfTargetSelect").value;
  let mcVer = document.getElementById("cfMcVersionSelect").value || "1.21.1";
  let loader = document.getElementById("cfLoaderSelect").value || "fabric";

  if (targetSel && targetSel !== "__auto__") {
    const verObj = state.versions.find((v) => v.id === targetSel);
    if (verObj) {
      mcVer = verObj.baseVersion || mcVer;
      const l = (verObj.loader || "").toLowerCase();
      if (["fabric", "quilt", "neoforge", "forge"].includes(l)) loader = l;
    }
    return { profileName: targetSel, mcVer, loader, autoCreate: false };
  }

  if (!loader) loader = "fabric";
  const cap = loader.charAt(0).toUpperCase() + loader.slice(1);
  const autoName = `${cap} ${mcVer}`;
  return { profileName: autoName, mcVer, loader, autoCreate: true };
}

function _cfClassToMrType(classId) {
  if (Number(classId) === 12) return "resourcepack";
  if (Number(classId) === 6552) return "shader";
  return "mod";
}

function runCfSearch(index = 0) {
  if (!bridge) return;
  state.cfIndex = Math.max(0, index);
  const grid = document.getElementById("cfModsGrid");
  const isMr = state.cfSource === "modrinth";
  grid.innerHTML = Array.from({ length: 8 }, () => `<div class="cf-skeleton"></div>`).join("");

  const query = document.getElementById("cfSearchInput").value.trim();
  const mcVer = document.getElementById("cfMcVersionSelect").value;
  const loader = state.cfClassId === 6 ? document.getElementById("cfLoaderSelect").value : "";
  const sortField = Number(document.getElementById("cfSortSelect").value) || 2;
  if (isMr && bridge.searchModrinth) {
    bridge.searchModrinth(query, mcVer, loader, _cfClassToMrType(state.cfClassId), state.cfIndex);
  } else {
    bridge.searchCurseForge(query, mcVer, loader, sortField, state.cfIndex, state.cfClassId);
  }
}

function renderCfModsGrid() {
  const grid = document.getElementById("cfModsGrid");
  grid.innerHTML = "";
  const isMr = state.cfSource === "modrinth";
  if (!state.cfMods.length) {
    grid.innerHTML = `<div class="empty-hint">По вашему запросу ничего не найдено</div>`;
    return;
  }
  state.cfMods.forEach((m) => {
    const card = document.createElement("div");
    card.className = "cf-card";
    const installed = !isMr && isModInstalledInTarget(m);
    const curTarget = resolveInstallTarget();
    const qState = _getQueueStateForMod(isMr ? "modrinth" : "curseforge", m.id, curTarget.profileName);
    const loadersHtml = (m.loaders || m.categories || [])
      .slice(0, 3)
      .map((l) => {
        const low = String(l).toLowerCase();
        let cls = "ver-tag";
        if (low.includes("fabric")) cls += " ver-tag-fabric";
        else if (low.includes("neoforge")) cls += " ver-tag-neoforge";
        else if (low.includes("forge")) cls += " ver-tag-forge";
        else if (low.includes("quilt")) cls += " ver-tag-quilt";
        return `<span class="${cls}">${esc(l)}</span>`;
      })
      .join("");
    const logo = m.logoUrl || m.iconUrl || "../assets/icon.svg";
    const name = m.name || m.title || "";
    const author = m.authors || m.author || (isMr ? "Modrinth" : "CurseForge");
    const dlCount = m.downloadCount ?? m.downloads ?? 0;
    const summary = m.summary || m.description || "";
    card.innerHTML = `
      <div class="cf-card-head">
        <img class="cf-logo" src="${esc(logo)}" alt="" />
        <div class="cf-meta">
          <div class="cf-title" title="${esc(name)}">${esc(name)}</div>
          <div class="cf-author">${esc(author)} • ↓ ${formatDownloads(dlCount)}</div>
        </div>
      </div>
      <div class="cf-summary">${esc(summary)}</div>
      <div class="ver-tags">${loadersHtml}</div>
      <div class="cf-card-footer">
        <button class="ghost-btn" data-act="files">Файлы</button>
        ${
          installed
            ? `<button class="installed-btn" style="flex:1" data-act="install" disabled>✓ Установлено</button>`
            : qState.status === "active"
            ? `<button class="queued-btn" style="flex:1" data-act="install" disabled>⏳ Установка...</button>`
            : qState.status === "queued"
            ? `<button class="queued-btn" style="flex:1" data-act="install" disabled>В очереди (#${qState.pos})</button>`
            : `<button class="primary-btn" style="flex:1" data-act="install">${state.activeInstall ? "+ В очередь" : "Установить"}</button>`
        }
      </div>
    `;
    const installBtn = card.querySelector('[data-act="install"]');
    if (installBtn && !installed && qState.status === "idle") {
      installBtn.onclick = () => {
        const t = resolveInstallTarget();
        enqueueModInstall({
          source: isMr ? "modrinth" : "curseforge",
          modId: m.id,
          fileId: 0,
          name: name || String(m.id),
          profileName: t.profileName,
          mcVer: t.mcVer,
          loader: t.loader,
          autoCreate: t.autoCreate,
          classId: state.cfClassId,
          mrType: _cfClassToMrType(state.cfClassId),
        });
      };
    }
    card.querySelector('[data-act="files"]').onclick = () => {
      const t = resolveInstallTarget();
      state.cfFilesMode = isMr ? "modrinth" : "mods";
      document.getElementById("cfFilesModalTitle").textContent = `${name} (${t.mcVer})`;
      document.getElementById("cfFilesList").innerHTML = `<div class="empty-hint">Загрузка списка файлов...</div>`;
      document.getElementById("cfFilesModal").classList.remove("hidden");
      if (isMr && bridge.getModrinthVersions) {
        bridge.getModrinthVersions(String(m.id), t.mcVer, state.cfClassId === 6 ? t.loader : "", _cfClassToMrType(state.cfClassId));
      } else {
        bridge.getCurseForgeFiles(m.id, t.mcVer, state.cfClassId === 6 ? t.loader : "", state.cfClassId);
      }
    };
    grid.appendChild(card);
  });

  const page = Math.floor(state.cfIndex / 24) + 1;
  document.getElementById("cfPageLabel").textContent = `Страница ${page}`;
  document.getElementById("cfPrevBtn").disabled = state.cfIndex <= 0;
  document.getElementById("cfNextBtn").disabled = state.cfMods.length < 24;
}

function refreshInstalledModpacks(cb) {
  if (!bridge) {
    if (cb) cb();
    return;
  }
  bridge.getInstalledModpacks((raw) => {
    try {
      const res = JSON.parse(raw);
      if (res.ok && res.byModId) {
        state.installedModpacks = res.byModId;
      }
    } catch (_) {}
    const cntEl = document.getElementById("mpInstalledCount");
    if (cntEl) cntEl.textContent = Object.keys(state.installedModpacks || {}).length;
    if (cb) cb();
  });
}

function runModpackSearch(index = 0) {
  if (!bridge) return;
  state.mpIndex = Math.max(0, index);
  const grid = document.getElementById("modpacksGrid");
  grid.innerHTML = `<div class="empty-hint">Загрузка каталога модпаков CurseForge...</div>`;

  const query = document.getElementById("mpSearchInput").value.trim();
  const mcVer = document.getElementById("mpMcVersionSelect").value;
  const loader = document.getElementById("mpLoaderSelect").value;
  const sortField = Number(document.getElementById("mpSortSelect").value) || 2;
  bridge.searchCurseForge(query, mcVer, loader, sortField, state.mpIndex, 4471);
}

function renderModpacksGrid() {
  const grid = document.getElementById("modpacksGrid");
  if (!grid) return;
  grid.innerHTML = "";
  const cntEl = document.getElementById("mpInstalledCount");
  if (cntEl) cntEl.textContent = Object.keys(state.installedModpacks || {}).length;

  if (!state.mpPacks.length) {
    grid.innerHTML = `<div class="empty-hint">По вашему запросу модпаки не найдены</div>`;
    return;
  }
  state.mpPacks.forEach((m) => {
    const card = document.createElement("div");
    card.className = "cf-card";
    const installedEntry = (state.installedModpacks || {})[String(m.id)] || null;
    const isInstalled = !!(installedEntry && state.versions.some((v) => v.id === installedEntry.profileName));
    const loaderTags = (m.loaders || []).slice(0, 2).map((l) => `<span class="ver-tag">${esc(l)}</span>`).join("");
    const verTags = (m.versions || []).slice(0, 2).map((v) => `<span class="ver-tag">MC ${esc(v)}</span>`).join("");
    card.innerHTML = `
      <div class="cf-card-head">
        <img class="cf-logo" src="${esc(m.logoUrl || "../assets/icon.svg")}" alt="" />
        <div class="cf-meta">
          <div class="cf-title" title="${esc(m.name)}">${esc(m.name)}</div>
          <div class="cf-author">${esc(m.authors || "CurseForge")} • ↓ ${formatDownloads(m.downloadCount)}</div>
        </div>
      </div>
      <div class="cf-summary">${esc(m.summary)}</div>
      <div class="ver-tags">${loaderTags}${verTags}${isInstalled ? `<span class="ver-tag">✓ ${esc(installedEntry.profileName)}</span>` : ""}</div>
      <div class="cf-card-footer">
        <button class="ghost-btn" data-act="files">Версии</button>
        ${
          isInstalled
            ? `<button class="installed-btn" data-act="installed" disabled>✓ Установлено</button><button class="primary-btn" style="flex:1" data-act="open">Играть</button>`
            : `<button class="primary-btn" style="flex:1" data-act="install" ${state.cfBusy ? "disabled" : ""}>Установить сборку</button>`
        }
      </div>
    `;
    const installBtn = card.querySelector('[data-act="install"]');
    if (installBtn && !isInstalled) {
      installBtn.onclick = () => {
        if (state.cfBusy) return;
        const mcVer = document.getElementById("mpMcVersionSelect").value;
        const loader = document.getElementById("mpLoaderSelect").value;
        state.cfBusy = true;
        renderModpacksGrid();
        document.getElementById("progressText").textContent = `Подготовка модпака ${m.name}...`;
        bridge.installCurseForgeModpack(m.id, 0, m.name, mcVer, loader);
      };
    }
    const openBtn = card.querySelector('[data-act="open"]');
    if (openBtn && isInstalled) {
      openBtn.onclick = () => {
        selectVersion(installedEntry.profileName);
        switchView("play");
        toast(`Выбран модпак «${installedEntry.profileName}»`);
      };
    }
    card.querySelector('[data-act="files"]').onclick = () => {
      const mcVer = document.getElementById("mpMcVersionSelect").value;
      const loader = document.getElementById("mpLoaderSelect").value;
      state.cfFilesMode = "modpacks";
      document.getElementById("cfFilesModalTitle").textContent = `${m.name} — версии модпака`;
      document.getElementById("cfFilesList").innerHTML = `<div class="empty-hint">Загрузка версий модпака...</div>`;
      document.getElementById("cfFilesModal").classList.remove("hidden");
      bridge.getCurseForgeFiles(m.id, mcVer, loader, 4471);
    };
    grid.appendChild(card);
  });

  const page = Math.floor(state.mpIndex / 24) + 1;
  document.getElementById("mpPageLabel").textContent = `Страница ${page}`;
  document.getElementById("mpPrevBtn").disabled = state.mpIndex <= 0;
  document.getElementById("mpNextBtn").disabled = state.mpPacks.length < 24;
}

function openCreateProfileModal() {
  populateMcVersionDropdowns();
  const mcSel = document.getElementById("newProfileMcSelect");
  const cfMc = document.getElementById("cfMcVersionSelect").value;
  if (cfMc) mcSel.value = cfMc;
  suggestNewProfileName();
  document.getElementById("createProfileModal").classList.remove("hidden");
}

function suggestNewProfileName() {
  const mc = document.getElementById("newProfileMcSelect").value || "1.21.1";
  const loader = document.querySelector("#newProfileLoaderGroup .seg-btn.active")?.dataset.loader || "fabric";
  const cap = loader === "neoforge" ? "NeoForge" : loader.charAt(0).toUpperCase() + loader.slice(1);
  document.getElementById("newProfileNameInput").value = `${cap} ${mc}`;
}

function startLaunch(versionId, serverIp) {
  if (!bridge || state.isLaunching || state.runningVersion) return;
  state.isLaunching = true;
  state.runningVersion = versionId;
  document.getElementById("consoleLiveDot").classList.remove("hidden");
  document.getElementById("killGameBtn").classList.remove("hidden");
  document.getElementById("consoleStatusText").textContent = `Активный процесс: ${versionId}`;
  renderHeroAndDock();

  bridge.launchGame(versionId, serverIp || "", (raw) => {
    const res = JSON.parse(raw);
    if (!res.ok) {
      state.isLaunching = false;
      state.runningVersion = null;
      document.getElementById("consoleLiveDot").classList.add("hidden");
      document.getElementById("killGameBtn").classList.add("hidden");
      renderHeroAndDock();
      toast(res.error || "Не удалось запустить игру", true);
    }
  });
}

function openUpdateModal(upd) {
  state.latestUpdate = upd;
  document.getElementById("updateModalTitle").textContent = `Доступно обновление v${upd.latestVersion}`;
  document.getElementById("updateVersionMeta").textContent = `Текущая: v${upd.currentVersion} → Новая: v${upd.latestVersion} (${upd.repo})`;
  document.getElementById("updateNotesBox").textContent = upd.notes || "Описание релиза не указано.";
  const btn = document.getElementById("installUpdateBtn");
  btn.disabled = false;
  btn.textContent = upd.canSelfUpdate ? "Обновить и перезапустить" : "Скачать на GitHub";
  document.getElementById("updateModal").classList.remove("hidden");
}

function wireEvents() {
  // Titlebar drag & controls
  const tb = document.getElementById("titlebar");
  tb.addEventListener("mousedown", (e) => {
    if (e.target.closest("#windowControls")) return;
    if (e.button === 0) bridge?.startWindowDrag();
  });
  tb.addEventListener("dblclick", (e) => {
    if (!e.target.closest("#windowControls")) bridge?.toggleMaximizeWindow();
  });
  document.getElementById("btnMinimize").onclick = () => bridge?.minimizeWindow();
  document.getElementById("btnMaximize").onclick = () => bridge?.toggleMaximizeWindow();
  document.getElementById("btnClose").onclick = () => bridge?.closeWindow();

  // Navigation
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.onclick = () => switchView(btn.dataset.view);
  });
  document.querySelectorAll("[data-jump]").forEach((btn) => {
    btn.onclick = () => switchView(btn.dataset.jump);
  });

  // Play button
  document.getElementById("playButton").onclick = () => {
    const v = getSelectedVersionObj();
    if (v) startLaunch(v.id, "");
  };

  // Versions filter & search
  document.querySelectorAll("#versionFilterTabs .filter-pill").forEach((pill) => {
    pill.onclick = () => {
      state.versionFilter = pill.dataset.filter;
      document.querySelectorAll("#versionFilterTabs .filter-pill").forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      renderVersionsGrid();
    };
  });
  document.getElementById("versionSearchInput").oninput = (e) => {
    state.versionSearch = e.target.value;
    renderVersionsGrid();
  };

  // Content subtabs
  document.querySelectorAll(".subtab").forEach((t) => {
    t.onclick = () => {
      state.activeSubtab = t.dataset.subtab;
      document.querySelectorAll(".subtab").forEach((x) => x.classList.remove("active"));
      t.classList.add("active");
      renderContentSubtab();
    };
  });

  document.getElementById("openMcFolderBtn").onclick = () => bridge?.openFolder(state.config.minecraftDir || "");
  document.getElementById("openVersionGameDirBtn").onclick = () => {
    const v = getSelectedVersionObj();
    if (v) bridge?.openFolder(v.gameDir);
  };
  document.getElementById("contentVersionSelect").onchange = (e) => {
    selectVersion(e.target.value);
    loadSelectedContent();
  };
  document.getElementById("editContentVersionBtn").onclick = () => {
    const v = getSelectedVersionObj();
    if (v) openEditVersionModal(v.id);
  };
  document.getElementById("addLocalContentBtn").onclick = () => {
    const v = getSelectedVersionObj();
    if (!v || !["mods", "resourcepacks", "shaderpacks"].includes(state.activeSubtab)) return;
    bridge.pickAndAddContentFiles(v.id, state.activeSubtab, (raw) => {
      const res = JSON.parse(raw);
      if (res.ok) {
        state.versions = res.versions || state.versions;
        renderVersionsGrid();
        renderHeroAndDock();
        loadSelectedContent();
        toast(`Добавлено: ${(res.copied || []).join(", ")}`);
      }
    });
  };
  document.getElementById("addFromCfBtn").onclick = () => {
    const v = getSelectedVersionObj();
    if (!v) return;
    const map = { mods: 6, resourcepacks: 12, shaderpacks: 6552 };
    jumpToCurseForgeFor(v.id, map[state.activeSubtab] || 6);
  };

  // Console
  document.getElementById("consoleFilterInput").oninput = renderLogs;
  document.getElementById("clearLogsBtn").onclick = () => {
    state.logs = [];
    renderLogs();
  };
  document.getElementById("copyLogsBtn").onclick = () => {
    navigator.clipboard.writeText(state.logs.join("\n"));
    toast("Лог скопирован в буфер обмена");
  };
  document.getElementById("killGameBtn").onclick = () => bridge?.killGame();

  // Settings
  document.getElementById("ramSlider").oninput = (e) => {
    const val = Number(e.target.value);
    document.getElementById("ramReadout").textContent = `${val} MB (${(val / 1024).toFixed(1)} GB)`;
  };
  document.querySelectorAll("#gcPresetGroup .seg-btn").forEach((b) => {
    b.onclick = () => {
      document.querySelectorAll("#gcPresetGroup .seg-btn").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
    };
  });
  document.querySelectorAll("#themePresetsGroup .theme-chip").forEach((b) => {
    b.onclick = () => {
      state.config.themePreset = b.dataset.theme;
      applyTheme();
    };
  });
  document.querySelectorAll("#accentSwatches .swatch").forEach((s) => {
    s.onclick = () => {
      state.config.accent = s.dataset.accent;
      applyTheme();
    };
  });
  document.getElementById("customAccentPicker").oninput = (e) => {
    state.config.accent = "custom";
    state.config.customAccent = e.target.value;
    applyTheme();
  };
  document.getElementById("borderRadiusSelect").onchange = (e) => {
    state.config.borderRadius = e.target.value;
    applyTheme();
  };
  document.getElementById("heroStyleSelect").onchange = (e) => {
    state.config.heroStyle = e.target.value;
    applyTheme();
  };
  document.getElementById("compactModeCheck").onchange = (e) => {
    state.config.compactMode = e.target.checked;
    applyTheme();
  };

  document.getElementById("saveSettingsBtn").onclick = () => {
    const activeGc = document.querySelector("#gcPresetGroup .seg-btn.active")?.dataset.gc || "zgc";
    const patch = {
      ramMb: Number(document.getElementById("ramSlider").value),
      gcPreset: activeGc,
      customJvmArgs: document.getElementById("customJvmInput").value.trim(),
      windowWidth: Number(document.getElementById("winWidthInput").value) || 1280,
      windowHeight: Number(document.getElementById("winHeightInput").value) || 720,
      fullscreen: document.getElementById("fullscreenCheck").checked,
      onLaunch: document.getElementById("onLaunchSelect").value,
      themePreset: state.config.themePreset || "obsidian",
      accent: state.config.accent || "emerald",
      customAccent: state.config.customAccent || "#10b981",
      borderRadius: document.getElementById("borderRadiusSelect").value,
      heroStyle: document.getElementById("heroStyleSelect").value,
      compactMode: document.getElementById("compactModeCheck").checked,
      githubRepo: document.getElementById("githubRepoInput").value.trim(),
      checkUpdatesOnStart: document.getElementById("checkUpdatesCheck").checked,
      language: document.getElementById("langSelect").value,
    };
    bridge.saveConfig(JSON.stringify(patch), (raw) => {
      const res = JSON.parse(raw);
      if (res.ok) {
        state.config = res.config;
        applyTheme();
        applyTranslations();
        renderHeroAndDock();
        toast("Настройки сохранены");
      } else {
        toast(res.error || "Ошибка сохранения", true);
      }
    });
  };

  document.getElementById("browseMcDirBtn").onclick = () => {
    bridge.pickMinecraftDir((raw) => {
      const res = JSON.parse(raw);
      if (res.ok) {
        state.config.minecraftDir = res.path;
        state.versions = res.versions;
        state.accounts = res.accounts;
        populateSettings();
        renderAccountSidebar();
        renderVersionsGrid();
        renderHeroAndDock();
        toast("Путь .minecraft обновлён");
      }
    });
  };

  document.getElementById("browseJavaBtn").onclick = () => {
    bridge.pickJavaExe((raw) => {
      const res = JSON.parse(raw);
      if (res.ok) {
        state.config.customJavaPath = res.path;
        document.getElementById("javaPathInput").value = res.path;
      }
    });
  };

  document.getElementById("clearJavaBtn").onclick = () => {
    state.config.customJavaPath = "";
    document.getElementById("javaPathInput").value = "";
    bridge.saveConfig(JSON.stringify({ customJavaPath: "" }));
  };

  // Adoptium Java auto-install
  [8, 17, 21, 25].forEach((major) => {
    const btn = document.getElementById(`installJava${major}Btn`);
    if (btn) {
      btn.onclick = () => {
        const lbl = document.getElementById("javaStatusLabel");
        if (lbl) lbl.textContent = `Подготовка загрузки Java ${major}...`;
        btn.disabled = true;
        bridge?.installJava(major);
      };
    }
  });

  // Clear cache
  const clearCacheBtn = document.getElementById("clearCacheBtn");
  if (clearCacheBtn) {
    clearCacheBtn.onclick = () => {
      bridge?.clearLauncherCache((raw) => {
        const res = JSON.parse(raw);
        const lbl = document.getElementById("cacheStatusLabel");
        if (res.ok) {
          const msg = `Очищено: ${res.freedMb} МБ (${res.removedItems} файлов)`;
          if (lbl) lbl.textContent = msg;
          toast(msg);
        } else {
          toast(res.error || "Ошибка очистки кэша", true);
        }
      });
    };
  }

  // Crash Report Modal
  const closeCrashModal = () => document.getElementById("crashModal")?.classList.add("hidden");
  document.getElementById("closeCrashModalBtn")?.addEventListener("click", closeCrashModal);
  document.getElementById("dismissCrashModalBtn")?.addEventListener("click", closeCrashModal);
  document.getElementById("openCrashLogBtn")?.addEventListener("click", () => {
    if (state.lastCrashPath) bridge?.openFolder(state.lastCrashPath);
  });

  // Modrinth / CurseForge source tabs
  document.querySelectorAll("#cfSourceTabs .filter-pill").forEach((btn) => {
    btn.onclick = () => {
      document.querySelectorAll("#cfSourceTabs .filter-pill").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.cfSource = btn.dataset.source || "curseforge";
      runCfSearch(0);
    };
  });

  // GitHub Updater
  document.getElementById("checkUpdatesBtn").onclick = () => {
    const repo = document.getElementById("githubRepoInput").value.trim();
    state.updateManualTriggered = true;
    document.getElementById("updateStatusLabel").textContent = "Проверка релизов на GitHub...";
    bridge?.checkForUpdates(repo);
  };
  document.getElementById("sidebarUpdateBtn").onclick = () => {
    if (state.latestUpdate) openUpdateModal(state.latestUpdate);
  };
  document.getElementById("closeUpdateModalBtn").onclick = () => {
    document.getElementById("updateModal").classList.add("hidden");
  };
  document.getElementById("openReleasePageBtn").onclick = () => {
    if (state.latestUpdate?.htmlUrl) bridge?.openExternalUrl(state.latestUpdate.htmlUrl);
  };
  document.getElementById("installUpdateBtn").onclick = () => {
    if (!state.latestUpdate) return;
    if (!state.latestUpdate.canSelfUpdate) {
      bridge?.openExternalUrl(state.latestUpdate.htmlUrl);
      return;
    }
    document.getElementById("installUpdateBtn").disabled = true;
    document.getElementById("installUpdateBtn").textContent = "Обновление...";
    bridge?.installUpdate(state.latestUpdate.downloadUrl, state.latestUpdate.downloadKind);
  };

  // Account modal
  document.getElementById("openAccountModalBtn").onclick = () => {
    renderAccountsModal();
    document.getElementById("accountModal").classList.remove("hidden");
  };
  document.getElementById("closeAccountModalBtn").onclick = () => {
    document.getElementById("accountModal").classList.add("hidden");
  };

  // CurseForge & Create Profile
  document.getElementById("openCreateProfileBtn").onclick = openCreateProfileModal;
  document.getElementById("cfNewProfileBtn").onclick = openCreateProfileModal;
  document.getElementById("closeCreateProfileBtn").onclick = () => {
    document.getElementById("createProfileModal").classList.add("hidden");
  };
  document.getElementById("closeCfFilesBtn").onclick = () => {
    document.getElementById("cfFilesModal").classList.add("hidden");
  };
  document.getElementById("newProfileMcSelect").onchange = suggestNewProfileName;
  document.querySelectorAll("#newProfileLoaderGroup .seg-btn").forEach((b) => {
    b.onclick = () => {
      document.querySelectorAll("#newProfileLoaderGroup .seg-btn").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      suggestNewProfileName();
    };
  });
  document.getElementById("confirmCreateProfileBtn").onclick = () => {
    if (state.cfBusy) return;
    const name = document.getElementById("newProfileNameInput").value.trim();
    const mc = document.getElementById("newProfileMcSelect").value;
    const loader = document.querySelector("#newProfileLoaderGroup .seg-btn.active")?.dataset.loader || "fabric";
    if (!name) return;
    state.cfBusy = true;
    document.getElementById("createProfileModal").classList.add("hidden");
    bridge.createModdedProfile(name, mc, loader);
  };

  document.getElementById("cfSearchForm").onsubmit = (e) => {
    e.preventDefault();
    runCfSearch(0);
  };
  document.getElementById("cfMcVersionSelect").onchange = () => refreshInstalledCfState(() => runCfSearch(0));
  document.getElementById("cfLoaderSelect").onchange = () => refreshInstalledCfState(() => runCfSearch(0));
  document.getElementById("cfSortSelect").onchange = () => runCfSearch(0);
  document.getElementById("cfTargetSelect").onchange = () => {
    const val = document.getElementById("cfTargetSelect").value;
    if (val !== "__auto__") {
      const v = state.versions.find((x) => x.id === val);
      if (v) {
        syncCfFiltersFromTarget(v);
        refreshInstalledCfState(() => runCfSearch(0));
        return;
      }
    }
    refreshInstalledCfState(() => renderCfModsGrid());
  };
  document.getElementById("cfQueueClearBtn")?.addEventListener("click", () => {
    state.installQueue = [];
    renderQueueBar();
    renderCfModsGrid();
    toast("Очередь очищена");
  });
  // CurseForge Categories & Installed Summary
  document.getElementById("cfInstalledSummaryBtn").onclick = () => {
    const t = resolveInstallTarget();
    const verExists = state.versions.some((v) => v.id === t.profileName);
    if (verExists) selectVersion(t.profileName);
    const tabMap = { 6: "mods", 12: "resourcepacks", 6552: "shaderpacks" };
    state.activeSubtab = tabMap[state.cfClassId] || "mods";
    document.querySelectorAll(".subtab").forEach((x) => {
      x.classList.toggle("active", x.dataset.subtab === state.activeSubtab);
    });
    switchView("content");
  };
  document.querySelectorAll("#cfCategoryTabs .filter-pill").forEach((pill) => {
    pill.onclick = () => {
      state.cfClassId = Number(pill.dataset.classid) || 6;
      document.querySelectorAll("#cfCategoryTabs .filter-pill").forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      document.getElementById("cfLoaderSelect").disabled = state.cfClassId !== 6;
      refreshInstalledCfState(() => runCfSearch(0));
    };
  });

  // Modpacks Search, Filters & Pagination
  document.getElementById("mpSearchForm").onsubmit = (e) => {
    e.preventDefault();
    runModpackSearch(0);
  };
  document.getElementById("mpMcVersionSelect").onchange = () => runModpackSearch(0);
  document.getElementById("mpLoaderSelect").onchange = () => runModpackSearch(0);
  document.getElementById("mpSortSelect").onchange = () => runModpackSearch(0);
  document.getElementById("mpPrevBtn").onclick = () => {
    if (state.mpIndex >= 24) runModpackSearch(state.mpIndex - 24);
  };
  document.getElementById("mpNextBtn").onclick = () => {
    runModpackSearch(state.mpIndex + 24);
  };
  document.getElementById("mpInstalledSummaryBtn").onclick = () => {
    state.versionFilter = "modpack";
    document.querySelectorAll("#versionFilterTabs .filter-pill").forEach((p) => {
      p.classList.toggle("active", p.dataset.filter === "modpack");
    });
    renderVersionsGrid();
    switchView("versions");
  };

  // Edit Version Modal
  document.getElementById("closeEditVersionBtn").onclick = () => {
    document.getElementById("editVersionModal").classList.add("hidden");
  };
  document.querySelectorAll("#editVerLoaderGroup .seg-btn").forEach((b) => {
    b.onclick = () => {
      document.querySelectorAll("#editVerLoaderGroup .seg-btn").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
    };
  });
  document.getElementById("saveEditVersionBtn").onclick = () => {
    if (state.cfBusy || !state.editingVersionId) return;
    const newName = document.getElementById("editVerNameInput").value.trim();
    const mcVer = document.getElementById("editVerMcSelect").value;
    const loader = document.querySelector("#editVerLoaderGroup .seg-btn.active")?.dataset.loader || "vanilla";
    const isolated = document.getElementById("editVerIsolatedCheck").checked;
    const customRam = Number(document.getElementById("editVerRamInput").value) || 0;
    state.cfBusy = true;
    document.getElementById("editVersionModal").classList.add("hidden");
    bridge.updateVersionProfile(state.editingVersionId, newName, isolated, loader, mcVer, customRam);
  };
  document.getElementById("deleteVersionBtn").onclick = () => {
    if (!state.editingVersionId) return;
    if (!confirm(`Удалить версию «${state.editingVersionId}» и все её файлы?`)) return;
    bridge.deleteVersionProfile(state.editingVersionId, (raw) => {
      const res = JSON.parse(raw);
      document.getElementById("editVersionModal").classList.add("hidden");
      if (res.ok) {
        state.versions = res.versions || [];
        state.selectedVersion = state.versions[0]?.id || "";
        populateCfTargetSelect();
        renderVersionsGrid();
        renderHeroAndDock();
        toast("Версия удалена");
      } else {
        toast(res.error || "Ошибка удаления", true);
      }
    });
  };
  document.getElementById("editQuickCfMods").onclick = () => {
    document.getElementById("editVersionModal").classList.add("hidden");
    jumpToCurseForgeFor(state.editingVersionId, 6);
  };
  document.getElementById("editQuickCfRps").onclick = () => {
    document.getElementById("editVersionModal").classList.add("hidden");
    jumpToCurseForgeFor(state.editingVersionId, 12);
  };
  document.getElementById("editQuickCfShaders").onclick = () => {
    document.getElementById("editVersionModal").classList.add("hidden");
    jumpToCurseForgeFor(state.editingVersionId, 6552);
  };
  document.getElementById("editQuickManage").onclick = () => {
    document.getElementById("editVersionModal").classList.add("hidden");
    selectVersion(state.editingVersionId);
    switchView("content");
  };

  document.getElementById("cfPrevBtn").onclick = () => runCfSearch(Math.max(0, state.cfIndex - 24));
  document.getElementById("cfNextBtn").onclick = () => runCfSearch(state.cfIndex + 24);
  document.getElementById("addAccountForm").onsubmit = (e) => {
    e.preventDefault();
    const input = document.getElementById("newUsernameInput");
    const name = input.value.trim();
    if (!name) return;
    bridge.addOfflineAccount(name, (raw) => {
      const res = JSON.parse(raw);
      if (res.ok) {
        input.value = "";
        state.accounts = res.accounts;
        renderAccountSidebar();
        renderAccountsModal();
        toast(`Аккаунт ${res.username} добавлен`);
      } else {
        toast(res.error || "Неверный никнейм", true);
      }
    });
  };
}

function initBridge() {
  if (typeof QWebChannel === "undefined" || !window.qt?.webChannelTransport) {
    toast("Ошибка инициализации WebChannel", true);
    return;
  }
  new QWebChannel(window.qt.webChannelTransport, (channel) => {
    bridge = channel.objects.launcher;

    bridge.progressUpdated.connect((msg, pct) => {
      document.getElementById("progressText").textContent = msg;
      document.getElementById("progressPct").textContent = `${pct}%`;
      document.getElementById("progressFill").style.width = `${pct}%`;
      if (pct >= 100) {
        state.isLaunching = false;
        renderHeroAndDock();
      }
    });

    bridge.logReceived.connect((line) => {
      appendLog(line);
    });

    bridge.gameExited.connect((code) => {
      state.isLaunching = false;
      state.runningVersion = null;
      document.getElementById("consoleLiveDot").classList.add("hidden");
      document.getElementById("killGameBtn").classList.add("hidden");
      document.getElementById("consoleStatusText").textContent = `Последний код выхода: ${code}`;
      document.getElementById("progressText").textContent = code === 0 ? "Игра завершена" : `Выход с кодом ${code}`;
      document.getElementById("progressPct").textContent = "";
      document.getElementById("progressFill").style.width = "0%";
      renderHeroAndDock();
      if (code !== 0) {
        toast(`Minecraft завершился с кодом ${code}. Проверьте консоль.`, true);
      }
    });

    bridge.getInitialState((raw) => {
      const data = JSON.parse(raw);
      state.config = data.config || {};
      state.accounts = data.accounts || [];
      state.versions = data.versions || [];
      state.systemRamMb = data.systemRamMb || 16384;
      state.javaRuntimes = data.javaRuntimes || [];
      state.runningVersion = data.runningVersion || null;
      state.appVersion = data.appVersion || "1.2.0";
      state.selectedVersion = state.config.selectedVersion || state.versions[0]?.id || "";

      applyTheme();
      applyTranslations();
      populateSettings();
      populateMcVersionDropdowns();
      populateCfTargetSelect();
      renderAccountSidebar();
      renderVersionsGrid();
      renderHeroAndDock();

      if (state.config.githubRepo && state.config.checkUpdatesOnStart !== false) {
        state.updateManualTriggered = false;
        setTimeout(() => bridge?.checkForUpdates(state.config.githubRepo), 1800);
      }
    });

    bridge.updateCheckResult.connect((raw) => {
      const res = JSON.parse(raw);
      const lbl = document.getElementById("updateStatusLabel");
      if (!res.ok) {
        if (lbl) lbl.textContent = res.error || "Ошибка проверки";
        if (state.updateManualTriggered) toast(res.error || "Не удалось проверить обновления", true);
        state.updateManualTriggered = false;
        return;
      }
      if (res.repo) document.getElementById("githubRepoInput").value = res.repo;
      if (res.hasUpdate) {
        state.latestUpdate = res;
        document.getElementById("sidebarUpdateBtn").textContent = `Обновить до v${res.latestVersion}`;
        document.getElementById("sidebarUpdateBtn").classList.remove("hidden");
        if (lbl) lbl.textContent = `Доступна новая версия: v${res.latestVersion}`;
        openUpdateModal(res);
      } else {
        document.getElementById("sidebarUpdateBtn").classList.add("hidden");
        if (lbl) lbl.textContent = `Установлена актуальная версия v${res.currentVersion}`;
        if (state.updateManualTriggered) toast(`У вас последняя версия (v${res.currentVersion})`);
      }
      state.updateManualTriggered = false;
    });

    bridge.updateProgress.connect((msg, pct) => {
      document.getElementById("progressText").textContent = msg;
      document.getElementById("progressPct").textContent = `${pct}%`;
      document.getElementById("progressFill").style.width = `${pct}%`;
    });

    bridge.updateInstallResult.connect((raw) => {
      const res = JSON.parse(raw);
      if (!res.ok) {
        document.getElementById("installUpdateBtn").disabled = false;
        document.getElementById("installUpdateBtn").textContent = "Обновить и перезапустить";
        toast(res.error || "Ошибка обновления", true);
      }
    });

    if (bridge.javaInstallProgress) {
      bridge.javaInstallProgress.connect((msg, pct) => {
        const lbl = document.getElementById("javaStatusLabel");
        if (lbl) lbl.textContent = `${msg} (${pct}%)`;
        document.getElementById("progressText").textContent = msg;
        document.getElementById("progressPct").textContent = `${pct}%`;
        document.getElementById("progressFill").style.width = `${pct}%`;
      });
    }

    if (bridge.javaInstallFinished) {
      bridge.javaInstallFinished.connect((raw) => {
        const res = JSON.parse(raw);
        [8, 17, 21, 25].forEach((m) => {
          const btn = document.getElementById(`installJava${m}Btn`);
          if (btn) btn.disabled = false;
        });
        const lbl = document.getElementById("javaStatusLabel");
        if (res.ok) {
          state.javaRuntimes = res.javaRuntimes || state.javaRuntimes;
          if (lbl) lbl.textContent = `Установлена Java ${res.major} (${res.versionName})`;
          toast(`Java ${res.major} успешно установлена!`);
        } else {
          if (lbl) lbl.textContent = `Ошибка установки Java: ${res.error}`;
          toast(res.error || "Ошибка установки Java", true);
        }
      });
    }

    if (bridge.crashReportReady) {
      bridge.crashReportReady.connect((raw) => {
        const rep = JSON.parse(raw);
        if (!rep.ok) return;
        state.lastCrashPath = rep.sourcePath || "";
        document.getElementById("crashModalTitle").textContent = rep.title || "Игра завершилась с ошибкой";
        document.getElementById("crashModalSummary").textContent = rep.summary || "";
        document.getElementById("crashModalHint").textContent = rep.hint || "";
        document.getElementById("crashExcerptBox").textContent = rep.excerpt || "Лог пуст или недоступен.";
        const openBtn = document.getElementById("openCrashLogBtn");
        if (openBtn) openBtn.disabled = !state.lastCrashPath;
        document.getElementById("crashModal")?.classList.remove("hidden");
      });
    }

    if (bridge.mrSearchResult) {
      bridge.mrSearchResult.connect((raw) => {
        const res = JSON.parse(raw);
        if (state.cfSource !== "modrinth") return;
        if (!res.ok) {
          document.getElementById("cfModsGrid").innerHTML = `<div class="empty-hint">Ошибка Modrinth: ${esc(res.error)}</div>`;
          return;
        }
        state.cfMods = res.items || [];
        renderCfModsGrid();
        const prevBtn = document.getElementById("cfPrevBtn");
        const nextBtn = document.getElementById("cfNextBtn");
        if (prevBtn) prevBtn.disabled = (state.cfIndex || 0) <= 0;
        if (nextBtn) nextBtn.disabled = (state.cfIndex || 0) + 24 >= (res.totalHits || 0);
      });
    }

    if (bridge.mrVersionsResult) {
      bridge.mrVersionsResult.connect((raw) => {
        const res = JSON.parse(raw);
        const list = document.getElementById("cfFilesList");
        if (!res.ok) {
          list.innerHTML = `<div class="empty-hint">Ошибка Modrinth: ${esc(res.error)}</div>`;
          return;
        }
        const versions = res.versions || [];
        if (!versions.length) {
          list.innerHTML = `<div class="empty-hint">Совместимых файлов не найдено</div>`;
          return;
        }
        list.innerHTML = "";
        versions.forEach((v) => {
          const row = document.createElement("div");
          row.className = "content-row";
          row.innerHTML = `
            <div class="content-meta">
              <div class="content-name">${esc(v.fileName || v.name)}</div>
              <div class="muted-text">${esc(v.versionNumber)} • ${esc((v.loaders || []).join(", "))}</div>
            </div>
            <button class="primary-btn">Установить</button>
          `;
          row.querySelector("button").onclick = () => {
            const t = resolveInstallTarget();
            document.getElementById("cfFilesModal").classList.add("hidden");
            enqueueModInstall({
              source: "modrinth",
              modId: String(res.projectId),
              fileId: String(v.id),
              name: v.fileName || v.name || String(res.projectId),
              profileName: t.profileName,
              mcVer: t.mcVer,
              loader: t.loader,
              autoCreate: false,
              classId: state.cfClassId,
              mrType: _cfClassToMrType(state.cfClassId),
            });
          };
          list.appendChild(row);
        });
      });
    }

    if (bridge.mrInstallFinished) {
      bridge.mrInstallFinished.connect((raw) => {
        state.activeInstall = null;
        state.cfBusy = false;
        const res = JSON.parse(raw);
        if (res.ok) {
          if (res.versions) {
            state.versions = res.versions;
            renderVersionsList?.();
          }
          toast(`Установлено (Modrinth): ${res.fileName}`);
        } else {
          toast(res.error || "Ошибка установки с Modrinth", true);
        }
        renderQueueBar();
        renderCfModsGrid();
        processNextInQueue();
      });
    }

    bridge.cfMcVersionsResult.connect((raw) => {
      const res = JSON.parse(raw);
      if (res.ok && Array.isArray(res.versions) && res.versions.length) {
        state.mcReleaseVersions = res.versions;
        populateMcVersionDropdowns();
      }
    });

    bridge.cfSearchResult.connect((raw) => {
      const res = JSON.parse(raw);
      const isModpacks = Number(res.classId) === 4471;
      if (!res.ok) {
        const targetGrid = document.getElementById(isModpacks ? "modpacksGrid" : "cfModsGrid");
        if (targetGrid) targetGrid.innerHTML = `<div class="empty-hint">Ошибка CurseForge: ${esc(res.error)}</div>`;
        return;
      }
      if (isModpacks) {
        state.mpPacks = res.mods || [];
        renderModpacksGrid();
      } else {
        state.cfMods = res.mods || [];
        renderCfModsGrid();
      }
    });

    bridge.cfFilesResult.connect((raw) => {
      const res = JSON.parse(raw);
      const list = document.getElementById("cfFilesList");
      if (!res.ok) {
        list.innerHTML = `<div class="empty-hint">Ошибка: ${esc(res.error)}</div>`;
        return;
      }
      const files = res.files || [];
      if (!files.length) {
        list.innerHTML = `<div class="empty-hint">Совместимых файлов не найдено</div>`;
        return;
      }
      list.innerHTML = "";
      const isPackFiles = Number(res.classId) === 4471 || state.cfFilesMode === "modpacks";
      const installedFid = isPackFiles
        ? Number((state.installedModpacks[String(res.modId)] || {}).fileId || 0)
        : Number(state.installedCf.cfFileIds[String(res.modId)] || 0);
      files.slice(0, 15).forEach((f) => {
        const row = document.createElement("div");
        row.className = "cf-file-row";
        const rType = f.releaseType === 1 ? "Release" : f.releaseType === 2 ? "Beta" : "Alpha";
        const isThisFile = installedFid === Number(f.id);
        row.innerHTML = `
          <div class="content-main">
            <div class="content-name">${esc(f.displayName || f.fileName)}</div>
            <div class="content-meta">${esc(f.fileName)} • ${rType} • ${(f.gameVersions || []).slice(0, 4).join(", ")}</div>
          </div>
          ${
            isThisFile
              ? `<button class="installed-btn" disabled>✓ Установлено</button>`
              : `<button class="primary-btn">${isPackFiles ? "Установить сборку" : "Установить"}</button>`
          }
        `;
        if (!isThisFile) {
          row.querySelector("button").onclick = () => {
            state.cfBusy = true;
            document.getElementById("cfFilesModal").classList.add("hidden");
            if (isPackFiles) {
              const pack = state.mpPacks.find((p) => Number(p.id) === Number(res.modId));
              const packName = pack ? pack.name : "";
              const mcVer = document.getElementById("mpMcVersionSelect").value;
              const loader = document.getElementById("mpLoaderSelect").value;
              renderModpacksGrid();
              bridge.installCurseForgeModpack(res.modId, f.id, packName, mcVer, loader);
            } else {
              const t = resolveInstallTarget();
              enqueueModInstall({
                source: "curseforge",
                modId: res.modId,
                fileId: f.id,
                name: f.displayName || f.fileName || String(res.modId),
                profileName: t.profileName,
                mcVer: t.mcVer,
                loader: t.loader,
                autoCreate: t.autoCreate,
                classId: state.cfClassId,
              });
            }
          };
        }
        list.appendChild(row);
      });
    });

    bridge.cfInstallProgress.connect((msg, pct) => {
      document.getElementById("progressText").textContent = msg;
      document.getElementById("progressPct").textContent = `${pct}%`;
      document.getElementById("progressFill").style.width = `${pct}%`;
    });

    bridge.cfProfileCreated.connect((raw) => {
      state.cfBusy = false;
      const res = JSON.parse(raw);
      if (!res.ok) {
        toast(res.error || "Ошибка создания сборки", true);
        return;
      }
      state.versions = res.versions || state.versions;
      state.selectedVersion = res.profileName;
      populateCfTargetSelect();
      document.getElementById("cfTargetSelect").value = res.profileName;
      refreshInstalledCfState(() => renderCfModsGrid());
      renderVersionsGrid();
      renderHeroAndDock();
      toast(`Сборка «${res.profileName}» создана!`);
    });

    bridge.cfInstallFinished.connect((raw) => {
      state.activeInstall = null;
      state.cfBusy = false;
      const res = JSON.parse(raw);
      if (!res.ok) {
        document.getElementById("progressText").textContent = "Ошибка установки";
        document.getElementById("progressFill").style.width = "0%";
        document.getElementById("progressPct").textContent = "";
        toast(res.error || "Ошибка установки мода", true);
        renderQueueBar();
        renderCfModsGrid();
        processNextInQueue();
        return;
      }
      state.versions = res.versions || state.versions;
      state.selectedVersion = res.profileName;
      populateCfTargetSelect();
      document.getElementById("cfTargetSelect").value = res.profileName;
      if (res.installed) applyInstalledCfPayload(res.installed);
      renderQueueBar();
      renderCfModsGrid();
      renderVersionsGrid();
      renderHeroAndDock();
      toast(`Установлено в «${res.profileName}»: ${(res.installedFiles || []).join(", ")}`);
      processNextInQueue();
    });

    bridge.cfModpackInstallFinished.connect((raw) => {
      state.cfBusy = false;
      const res = JSON.parse(raw);
      if (!res.ok) {
        renderModpacksGrid();
        document.getElementById("progressText").textContent = "Ошибка установки модпака";
        document.getElementById("progressFill").style.width = "0%";
        document.getElementById("progressPct").textContent = "";
        toast(res.error || "Ошибка установки модпака", true);
        return;
      }
      state.versions = res.versions || state.versions;
      state.selectedVersion = res.profileName;
      if (res.installedModpacks?.byModId) {
        state.installedModpacks = res.installedModpacks.byModId;
      }
      populateCfTargetSelect();
      renderModpacksGrid();
      renderVersionsGrid();
      renderHeroAndDock();
      toast(`Модпак «${res.profileName}» установлен (${res.installedCount || 0} файлов)!`);
    });

    bridge.versionUpdated.connect((raw) => {
      state.cfBusy = false;
      const res = JSON.parse(raw);
      if (!res.ok) {
        toast(res.error || "Ошибка обновления версии", true);
        return;
      }
      state.versions = res.versions || state.versions;
      state.selectedVersion = res.profileName;
      populateCfTargetSelect();
      renderVersionsGrid();
      renderHeroAndDock();
      if (state.activeView === "content") loadSelectedContent();
      toast(`Версия «${res.profileName}» сохранена!`);
    });
  });
}

document.addEventListener("DOMContentLoaded", () => {
  wireEvents();
  initBridge();
});
