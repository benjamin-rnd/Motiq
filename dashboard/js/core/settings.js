// User settings, saved in localStorage.
//
// A setting that was never saved, or was saved with its default value, is
// not stored, so the defaults apply. For the connection, the defaults are
// the values in config.js (optional and gitignored, see config.js.example).
//
// Every write emits EVENTS.settingsChanged with { previous, next }.
const Settings = (() => {
  const fileConfig = typeof CONFIG !== 'undefined' ? CONFIG : {};

  function defaults() {
    return {
      baseUrl:        fileConfig.baseUrl ?? '',
      apiKey:         fileConfig.apiKey ?? '',
      theme:          DEFAULT_THEME,
      refreshSeconds: DEFAULT_REFRESH_SECONDS,
    };
  }

  function read() {
    const fallback = defaults();
    const theme = localStorage.getItem(STORAGE_KEYS.theme);
    const refresh = Number(localStorage.getItem(STORAGE_KEYS.refreshSeconds) ?? NaN);
    return {
      baseUrl:        localStorage.getItem(STORAGE_KEYS.baseUrl) ?? fallback.baseUrl,
      apiKey:         localStorage.getItem(STORAGE_KEYS.apiKey) ?? fallback.apiKey,
      theme:          Object.hasOwn(THEME_OPTIONS, theme) ? theme : fallback.theme,
      refreshSeconds: Number.isFinite(refresh) && refresh >= 0 ? refresh : fallback.refreshSeconds,
    };
  }

  // Saves a complete set of settings
  function write(settings) {
    const previous = read();
    const fallback = defaults();
    const next = { ...settings };
    // Keep config.js as the source while its value is unchanged, so later
    // edits to config.js still apply
    if (normalizeBaseUrl(next.baseUrl) === normalizeBaseUrl(fallback.baseUrl)) {
      next.baseUrl = fallback.baseUrl;
    }

    for (const [field, key] of Object.entries(STORAGE_KEYS)) {
      if (next[field] === fallback[field]) {
        localStorage.removeItem(key);
      } else {
        localStorage.setItem(key, String(next[field]));
      }
    }
    Events.emit(EVENTS.settingsChanged, { previous, next: read() });
  }

  // Saves some settings and keeps the others
  function update(changes) {
    write({ ...read(), ...changes });
  }

  function normalizeBaseUrl(url) {
    return url.trim().replace(/\/+$/, '');
  }

  function isConnectionConfigured(settings = read()) {
    return settings.baseUrl.trim() !== '' && settings.apiKey !== '';
  }

  function isConnectionChanged(previous, next) {
    return normalizeBaseUrl(previous.baseUrl) !== normalizeBaseUrl(next.baseUrl)
      || previous.apiKey !== next.apiKey;
  }

  return { defaults, read, write, update, normalizeBaseUrl, isConnectionConfigured, isConnectionChanged };
})();
