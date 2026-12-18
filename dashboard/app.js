// MARK: Settings
// Settings saved in the settings dialog live in localStorage. A setting that
// was never saved, or was saved with its default value, is not stored, so
// the defaults (for the connection: the values in config.js) apply.
const FILE_CONFIG = typeof CONFIG !== 'undefined' ? CONFIG : {};

const STORAGE_KEYS = {
  baseUrl:        'motiq-base-url',
  apiKey:         'motiq-api-key',
  theme:          'motiq-theme',
  refreshSeconds: 'motiq-refresh-seconds',
};

const THEMES = ['light', 'dark', 'system'];

function defaultSettings() {
  return {
    baseUrl:        FILE_CONFIG.baseUrl ?? '',
    apiKey:         FILE_CONFIG.apiKey ?? '',
    theme:          'system',
    refreshSeconds: 300,
  };
}

function readSettings() {
  const defaults = defaultSettings();
  const theme = localStorage.getItem(STORAGE_KEYS.theme);
  const refresh = Number(localStorage.getItem(STORAGE_KEYS.refreshSeconds) ?? NaN);
  return {
    baseUrl:        localStorage.getItem(STORAGE_KEYS.baseUrl) ?? defaults.baseUrl,
    apiKey:         localStorage.getItem(STORAGE_KEYS.apiKey) ?? defaults.apiKey,
    theme:          THEMES.includes(theme) ? theme : defaults.theme,
    refreshSeconds: Number.isFinite(refresh) && refresh >= 0 ? refresh : defaults.refreshSeconds,
  };
}

function writeSettings(settings) {
  const defaults = defaultSettings();
  for (const [field, key] of Object.entries(STORAGE_KEYS)) {
    if (settings[field] === defaults[field]) {
      localStorage.removeItem(key);
    } else {
      localStorage.setItem(key, String(settings[field]));
    }
  }
}

function normalizeBaseUrl(url) {
  return url.trim().replace(/\/+$/, '');
}

// MARK: Theme
const darkSchemeQuery = window.matchMedia('(prefers-color-scheme: dark)');

function resolveTheme(theme) {
  if (theme === 'system') return darkSchemeQuery.matches ? 'dark' : 'light';
  return theme;
}

function applyTheme() {
  document.documentElement.dataset.theme = resolveTheme(readSettings().theme);
}

// Runs before the page renders, so it never flashes in the wrong theme
applyTheme();

document.addEventListener('DOMContentLoaded', () => {

  // MARK: Theme toggle
  // Switches between light and dark explicitly, which also leaves "System"
  const themeToggle = document.getElementById('theme-toggle');
  themeToggle.addEventListener('click', () => {
    const isDark = document.documentElement.dataset.theme === 'dark';
    writeSettings({ ...readSettings(), theme: isDark ? 'light' : 'dark' });
    applyTheme();
    applyThemeToCharts();
  });

  darkSchemeQuery.addEventListener('change', () => {
    if (readSettings().theme !== 'system') return;
    applyTheme();
    applyThemeToCharts();
  });

  // MARK: Sidebar collapse
  const sidebar = document.getElementById('sidebar');
  const mainWrapper = document.getElementById('main-wrapper');
  const sidebarToggle = document.getElementById('sidebar-toggle');

  function updateMainMargin() {
    const collapsed = sidebar.classList.contains('collapsed');
    const width = getComputedStyle(document.documentElement)
      .getPropertyValue(collapsed ? '--sidebar-width-collapsed' : '--sidebar-width').trim();
    mainWrapper.style.marginLeft = width;
  }

  sidebarToggle.addEventListener('click', () => {
    sidebar.classList.toggle('collapsed');
    updateMainMargin();
  });

  // MARK: API helpers
  async function apiFetch(path) {
    const { baseUrl, apiKey } = readSettings();
    const res = await fetch(`${normalizeBaseUrl(baseUrl)}${path}`, {
      headers: { 'X-API-Key': apiKey }
    });
    if (!res.ok) throw new Error(`API error: ${res.status}`);
    return res.json();
  }

  function isConnectionConfigured() {
    const { baseUrl, apiKey } = readSettings();
    return baseUrl.trim() !== '' && apiKey !== '';
  }

  const CONNECTION_TIMEOUT_MS = 5000;

  // Calls /health with the given values, which need not be saved yet.
  // Resolves to { ok, message } and never throws.
  async function testConnection(baseUrl, apiKey) {
    if (normalizeBaseUrl(baseUrl) === '') return { ok: false, message: 'Enter a base URL first.' };
    if (apiKey === '') return { ok: false, message: 'Enter an API key first.' };

    let res;
    try {
      res = await fetch(`${normalizeBaseUrl(baseUrl)}/health`, {
        headers: { 'X-API-Key': apiKey },
        signal: AbortSignal.timeout(CONNECTION_TIMEOUT_MS),
      });
    } catch (err) {
      if (err.name === 'TimeoutError') {
        return { ok: false, message: `No response within ${CONNECTION_TIMEOUT_MS / 1000} seconds.` };
      }
      // fetch gives no details here: the URL may be wrong, the server down,
      // or the request blocked by CORS
      return { ok: false, message: 'Server not reachable. Check the URL and the API\'s CORS settings.' };
    }

    if (res.ok) return { ok: true, message: 'Connected.' };
    if (res.status === 401 || res.status === 403) return { ok: false, message: 'Invalid API key.' };
    if (res.status === 404) return { ok: false, message: 'No Motiq API found at this URL.' };
    return { ok: false, message: `Server responded with status ${res.status}.` };
  }

  function setValue(id, value) {
    const el = document.getElementById(id);
    if (el) el.textContent = value;
  }

  function formatNumber(n) {
    if (n == null) return '—';
    return Number(n).toLocaleString('en-US');
  }

  function formatDuration(seconds) {
    if (seconds == null) return '—';
    const m = Math.round(seconds / 60);
    return `${m} min`;
  }

  // MARK: Color palette
  // Charts pick colors from the front of this array in order.
  // A chart needing 1 color gets palette[0], 2 colors get [0,1] etc.
  const PALETTE = [
    '#4a90d9',
    '#f5c842',
    '#5cbd8a',
    '#e8734a',
    '#a06cd5',
    '#e05c7a',
    '#4bbfc9',
  ];

  function paletteColors(n) {
    return Array.from({ length: n }, (_, i) => PALETTE[i % PALETTE.length]);
  }

  Chart.defaults.font.family = "'Inter', system-ui, -apple-system, sans-serif";

  function getTextColor() {
    return getComputedStyle(document.documentElement)
      .getPropertyValue('--text-secondary').trim();
  }

  function getGridColor() {
    return getComputedStyle(document.documentElement)
      .getPropertyValue('--border').trim();
  }

  // Every chart, keyed by its canvas id. A refresh draws the charts again,
  // and Chart.js only allows one chart per canvas, so the old one is
  // destroyed first. Only the first load animates.
  const charts = new Map();
  let animateCharts = true;

  function createChart(canvas, config) {
    charts.get(canvas.id)?.destroy();
    if (!animateCharts) config.options.animation = false;
    const chart = new Chart(canvas.getContext('2d'), config);
    charts.set(canvas.id, chart);
    return chart;
  }

  // Bar charts read their grid and tick colors from CSS variables when they
  // are created, so they are recolored when the theme changes.
  function applyThemeToCharts() {
    const text = getTextColor();
    const grid = getGridColor();
    for (const chart of charts.values()) {
      if (chart.config.type !== 'bar') continue;
      chart.options.scales.x.grid.color = grid;
      chart.options.scales.x.ticks.color = text;
      chart.options.scales.y.ticks.color = text;
      chart.update('none');
    }
  }

  function sortDescending(labels, values, absolutes = []) {
    const paired = labels.map((label, i) => ({ label, value: values[i], absolute: absolutes[i] ?? null }));
    paired.sort((a, b) => b.value - a.value);
    return {
      labels:    paired.map(p => p.label),
      values:    paired.map(p => p.value),
      absolutes: paired.map(p => p.absolute),
    };
  }

  // Marks a scrolling legend with .has-more while entries are hidden below,
  // which fades out its bottom edge as a hint to scroll.
  // Called again on every refresh, so listeners are only added once.
  const watchedLegends = new WeakMap();

  function watchLegendOverflow(legend) {
    const existing = watchedLegends.get(legend);
    if (existing) {
      existing();
      return;
    }
    const update = () => {
      const hiddenBelow = legend.scrollHeight - legend.scrollTop - legend.clientHeight;
      legend.classList.toggle('has-more', hiddenBelow > 1);
    };
    legend.addEventListener('scroll', update, { passive: true });
    new ResizeObserver(update).observe(legend);
    watchedLegends.set(legend, update);
    update();
  }

  // MARK: Generic donut chart
  const DONUT_SIZE = 120; // px, matches .donut-wrap canvas in style.css
  // labels, pcts, abs are parallel arrays; colors picked from palette in order.
  function renderDonut(canvasId, legendId, labels, pcts, abs = []) {
    const colors = paletteColors(labels.length);
    const canvas = document.getElementById(canvasId);
    // Render at the displayed size. Letting Chart.js size the canvas while CSS
    // forces it smaller breaks hit detection, so hover tooltips never show.
    canvas.width = DONUT_SIZE;
    canvas.height = DONUT_SIZE;

    const legend = document.getElementById(legendId);
    if (legend) {
      legend.innerHTML = labels.map((label, i) => {
        const absStr = abs[i] != null ? ` (${abs[i]})` : '';
        return `
          <div class="donut-legend-item">
            <span class="donut-legend-dot" style="background:${colors[i]}"></span>
            ${label}: ${pcts[i]}%${absStr}
          </div>`;
      }).join('');
    }

    if (legend?.classList.contains('donut-legend--scroll')) {
      watchLegendOverflow(legend);
    }

    return createChart(canvas, {
      type: 'doughnut',
      data: {
        labels,
        datasets: [{
          data: pcts,
          backgroundColor: colors,
          borderWidth: 0,
          hoverOffset: 4,
        }]
      },
      options: {
        responsive: false,
        cutout: '68%',
        plugins: {
          legend: { display: false },
          // Same content as the bar chart tooltips: name, then share and count
          tooltip: {
            callbacks: {
              title: (items) => items[0].label,
              label: (ctx) => {
                const a = abs[ctx.dataIndex];
                return a != null ? ` ${ctx.raw}% (${a})` : ` ${ctx.raw}%`;
              }
            }
          }
        }
      }
    });
  }

  // MARK: Generic bar chart
  function renderBarChart(canvasId, labels, values, absolutes = []) {
    const barHeight = 28;
    const padding = 40;
    const totalHeight = labels.length * barHeight + padding;
    const canvas = document.getElementById(canvasId);
    const wrap = canvas?.closest('.chart-wrap');
    if (wrap) wrap.style.height = `${totalHeight}px`;

    return createChart(canvas, {
      type: 'bar',
      data: {
        labels,
        datasets: [{
          data: values,
          backgroundColor: PALETTE[0],
          borderRadius: 4,
          borderSkipped: false,
        }]
      },
      options: {
        indexAxis: 'y',
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (ctx) => {
                const abs = absolutes[ctx.dataIndex];
                return abs != null ? ` ${ctx.raw}% (${abs})` : ` ${ctx.raw}%`;
              }
            }
          }
        },
        scales: {
          x: {
            grid: { color: getGridColor() },
            ticks: {
              color: getTextColor(),
              font: { family: "'Inter', system-ui, -apple-system, sans-serif", size: 11 },
              callback: (v) => `${v}%`
            },
            max: 100,
          },
          y: {
            grid: { display: false },
            ticks: {
              color: getTextColor(),
              font: { family: "'Inter', system-ui, -apple-system, sans-serif", size: 12 },
            }
          }
        }
      }
    });
  }

  // MARK: Load data
  let loadInFlight = null;
  let lastLoadedAt = 0;

  // Overlapping calls (a refresh tick while a load runs) share one load
  function loadOverview() {
    loadInFlight ??= fetchAndRenderOverview().finally(() => {
      loadInFlight = null;
    });
    return loadInFlight;
  }

  async function fetchAndRenderOverview() {
    if (!isConnectionConfigured()) return;
    try {
      const [users, sessions, nvr7, nvr30, devices, environment] = await Promise.all([
        apiFetch('/analytics/users/active'),
        apiFetch('/analytics/sessions/summary'),
        apiFetch('/analytics/users/new-vs-returning?days=7'),
        apiFetch('/analytics/users/new-vs-returning?days=30'),
        apiFetch('/analytics/devices/breakdown'),
        apiFetch('/analytics/environment/breakdown'),
      ]);

      // MARK: Usage
      setValue('stat-dau',      formatNumber(users.dau));
      setValue('stat-mau',      formatNumber(users.mau));
      setValue('stat-sessions', formatNumber(sessions.sessions_today));
      setValue('stat-spd-7d',   sessions.avg_sessions_last_7d?.toFixed(1) ?? '—');
      setValue('stat-spd-30d',  sessions.avg_sessions_last_30d?.toFixed(1) ?? '—');
      setValue('stat-duration', formatDuration(sessions.avg_duration_per_session_30d));

      // New vs. Returning (7d)
      renderDonut(
        'chart-nvr-7d', 'legend-nvr-7d',
        ['Returning', 'New'],
        [nvr7.percentage.returning_users, nvr7.percentage.new_users],
        [nvr7.absolute.returning_users,   nvr7.absolute.new_users]
      );
      // New vs. Returning (30d)
      renderDonut(
        'chart-nvr-30d', 'legend-nvr-30d',
        ['Returning', 'New'],
        [nvr30.percentage.returning_users, nvr30.percentage.new_users],
        [nvr30.absolute.returning_users,   nvr30.absolute.new_users]
      );

      // MARK: Devices
      const devSorted = sortDescending(
        Object.keys(devices.percentage),
        Object.values(devices.percentage),
        Object.values(devices.absolute)
      );
      renderBarChart('chart-devices', devSorted.labels, devSorted.values, devSorted.absolutes);

      // MARK: Environment
      // OS Version
      const osKeys = Object.keys(environment.os_version.percentage);
      // Sorted by share so the most common versions are visible without scrolling
      const osSorted = sortDescending(
        osKeys,
        osKeys.map(k => environment.os_version.percentage[k]),
        osKeys.map(k => environment.os_version.absolute[k])
      );
      renderDonut(
        'chart-os', 'legend-os',
        osSorted.labels, osSorted.values, osSorted.absolutes
      );

      // Color Scheme
      const csKeys = Object.keys(environment.color_scheme.percentage);
      renderDonut(
        'chart-color-scheme', 'legend-color-scheme',
        csKeys.map(k => k.charAt(0).toUpperCase() + k.slice(1)),
        csKeys.map(k => environment.color_scheme.percentage[k]),
        csKeys.map(k => environment.color_scheme.absolute[k])
      );

      // Orientation
      const orKeys = Object.keys(environment.orientation.percentage);
      renderDonut(
        'chart-orientation', 'legend-orientation',
        orKeys.map(k => k.charAt(0).toUpperCase() + k.slice(1)),
        orKeys.map(k => environment.orientation.percentage[k]),
        orKeys.map(k => environment.orientation.absolute[k])
      );

      // Connectivity
      const conKeys = Object.keys(environment.connectivity.percentage);
      renderDonut(
        'chart-connectivity', 'legend-connectivity',
        conKeys.map(k => k === 'wifi' ? 'WiFi' : k.charAt(0).toUpperCase() + k.slice(1)),
        conKeys.map(k => environment.connectivity.percentage[k]),
        conKeys.map(k => environment.connectivity.absolute[k])
      );

      // Accessibility Features
      const accSorted = sortDescending(
        Object.keys(environment.accessibility_features.percentage).map(k =>
          k.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())
        ),
        Object.values(environment.accessibility_features.percentage),
        Object.values(environment.accessibility_features.absolute)
      );
      renderBarChart('chart-accessibility', accSorted.labels, accSorted.values, accSorted.absolutes);

      lastLoadedAt = Date.now();
      animateCharts = false;
    } catch (err) {
      console.error('Failed to load overview data:', err);
    }
  }

  // MARK: Auto-refresh
  // Refreshes are skipped while the tab is hidden. A refresh missed that
  // way runs as soon as the tab is visible again.
  let refreshTimer = null;

  function refreshIntervalMs() {
    return readSettings().refreshSeconds * 1000;
  }

  function scheduleRefresh() {
    clearInterval(refreshTimer);
    refreshTimer = null;
    const interval = refreshIntervalMs();
    if (interval === 0) return;
    refreshTimer = setInterval(() => {
      if (!document.hidden) loadOverview();
    }, interval);
  }

  document.addEventListener('visibilitychange', () => {
    const interval = refreshIntervalMs();
    if (document.hidden || interval === 0 || lastLoadedAt === 0) return;
    if (Date.now() - lastLoadedAt >= interval) loadOverview();
  });

  // MARK: Settings dialog
  const settingsDialog = document.getElementById('settings-dialog');
  const settingsForm = document.getElementById('settings-form');
  const baseUrlInput = document.getElementById('settings-base-url');
  const apiKeyInput = document.getElementById('settings-api-key');
  const keyVisibilityButton = document.getElementById('settings-key-visibility');
  const testButton = document.getElementById('settings-test');
  const testStatus = document.getElementById('settings-test-status');
  const refreshSelect = document.getElementById('settings-refresh');

  // Each test gets a number, so a slow answer to an older test is ignored
  let testRun = 0;

  function showStatus(message, state = null) {
    testStatus.textContent = message;
    testStatus.classList.toggle('is-ok', state === 'ok');
    testStatus.classList.toggle('is-error', state === 'error');
  }

  function setKeyVisible(visible) {
    apiKeyInput.type = visible ? 'text' : 'password';
    keyVisibilityButton.textContent = visible ? 'Hide' : 'Show';
  }

  function fillSettingsForm(settings) {
    baseUrlInput.value = settings.baseUrl;
    apiKeyInput.value = settings.apiKey;
    settingsForm.elements.theme.value = settings.theme;
    const refresh = String(settings.refreshSeconds);
    const known = [...refreshSelect.options].some(o => o.value === refresh);
    refreshSelect.value = known ? refresh : String(defaultSettings().refreshSeconds);
    testRun++;
    showStatus('');
  }

  function openSettings(message = '') {
    fillSettingsForm(readSettings());
    setKeyVisible(false);
    settingsDialog.showModal();
    showStatus(message);
  }

  document.getElementById('settings-open').addEventListener('click', () => openSettings());
  document.getElementById('settings-cancel').addEventListener('click', () => settingsDialog.close());

  document.getElementById('settings-reset').addEventListener('click', () => {
    fillSettingsForm(defaultSettings());
    showStatus('Defaults filled in. Save to apply them.');
  });

  keyVisibilityButton.addEventListener('click', () => {
    setKeyVisible(apiKeyInput.type === 'password');
  });

  // A test result no longer applies once the values it tested change
  for (const input of [baseUrlInput, apiKeyInput]) {
    input.addEventListener('input', () => {
      testRun++;
      showStatus('');
    });
  }

  testButton.addEventListener('click', async () => {
    const run = ++testRun;
    testButton.disabled = true;
    showStatus('Testing…');
    const result = await testConnection(baseUrlInput.value, apiKeyInput.value.trim());
    testButton.disabled = false;
    if (run !== testRun) return;
    showStatus(result.message, result.ok ? 'ok' : 'error');
  });

  settingsForm.addEventListener('submit', (event) => {
    event.preventDefault();

    const baseUrl = normalizeBaseUrl(baseUrlInput.value);
    if (baseUrl !== '' && !/^https?:\/\/\S+$/i.test(baseUrl)) {
      showStatus('The base URL must start with http:// or https://.', 'error');
      baseUrlInput.focus();
      return;
    }

    const previous = readSettings();
    const next = {
      baseUrl,
      apiKey: apiKeyInput.value.trim(),
      theme: settingsForm.elements.theme.value,
      refreshSeconds: Number(refreshSelect.value),
    };
    // Keep config.js as the source while its value is unchanged, so later
    // edits to config.js still apply
    const defaults = defaultSettings();
    if (next.baseUrl === normalizeBaseUrl(defaults.baseUrl)) next.baseUrl = defaults.baseUrl;

    writeSettings(next);
    settingsDialog.close();

    applyTheme();
    applyThemeToCharts();
    scheduleRefresh();

    const connectionChanged =
      normalizeBaseUrl(previous.baseUrl) !== normalizeBaseUrl(next.baseUrl) ||
      previous.apiKey !== next.apiKey;
    if (connectionChanged) loadOverview();
  });

  // MARK: About dialog
  const aboutDialog = document.getElementById('about-dialog');
  const aboutVersion = document.getElementById('about-version');
  const aboutServer = document.getElementById('about-server');

  // Each opening gets a number, so a slow answer from an earlier one is ignored
  let aboutRun = 0;

  // The version comes from the API's /health endpoint, which reads it from
  // api/pyproject.toml. The dashboard cannot read that file itself: pages
  // opened from file:// may not fetch other local files.
  async function loadApiVersion() {
    const run = ++aboutRun;
    if (!isConnectionConfigured()) {
      aboutVersion.textContent = 'Not connected';
      return;
    }
    aboutVersion.textContent = 'Loading…';
    let text;
    try {
      const health = await apiFetch('/health');
      text = health.version ?? 'Unknown';
    } catch {
      text = 'Unavailable';
    }
    if (run === aboutRun) aboutVersion.textContent = text;
  }

  document.getElementById('about-open').addEventListener('click', () => {
    const baseUrl = normalizeBaseUrl(readSettings().baseUrl);
    aboutServer.textContent = baseUrl || 'Not configured';
    aboutServer.title = baseUrl;
    aboutDialog.showModal();
    loadApiVersion();
  });

  // MARK: Start
  if (isConnectionConfigured()) {
    loadOverview();
  } else {
    openSettings('Enter the base URL and API key of your Motiq API.');
  }
  scheduleRefresh();
});