// Requests to the Motiq API. Paths are defined in ENDPOINTS (constants.js).
const Api = (() => {
  // A failed request, with the text the cards show for it
  class ApiError extends Error {
    constructor(message, notice, options) {
      super(message, options);
      this.notice = notice;
    }
  }

  // GETs a path with the saved connection settings. Throws on any failure.
  // Adds the app selected in the app switcher as ?app_id=… unless
  // forSelectedApp is false (nothing is added while all apps are selected).
  // params are added to the query; those that are null or undefined are left out.
  async function get(path, { forSelectedApp = true, params = {} } = {}) {
    const { baseUrl, apiKey } = Settings.read();
    const url = new URL(`${Settings.normalizeBaseUrl(baseUrl)}${path}`);
    const appId = forSelectedApp ? Apps.selected() : null;
    if (appId !== null) url.searchParams.set('app_id', appId);
    for (const [name, value] of Object.entries(params)) {
      if (value != null) url.searchParams.set(name, value);
    }

    let res;
    try {
      res = await fetch(url, {
        headers: { 'X-API-Key': apiKey },
        signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
      });
    } catch (err) {
      throw new ApiError('API not reachable', LOAD_ERROR_NOTICES.unreachable, { cause: err });
    }
    if (!res.ok) {
      const isKeyInvalid = res.status === 401 || res.status === 403;
      throw new ApiError(`API error: ${res.status}`,
        isKeyInvalid ? LOAD_ERROR_NOTICES.invalidApiKey : LOAD_ERROR_NOTICES.other);
    }
    return res.json();
  }

  // The text to show in the cards for an error thrown while loading a page
  function errorNotice(err) {
    return err instanceof ApiError ? err.notice : LOAD_ERROR_NOTICES.other;
  }

  // Calls /health with the given values, which need not be saved yet.
  // Resolves to { ok, message } and never throws.
  async function testConnection(baseUrl, apiKey) {
    const url = Settings.normalizeBaseUrl(baseUrl);
    if (url === '') return { ok: false, message: 'Enter a base URL first.' };
    if (apiKey === '') return { ok: false, message: 'Enter an API key first.' };

    let res;
    try {
      res = await fetch(`${url}${ENDPOINTS.health}`, {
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

  return { get, errorNotice, testConnection };
})();
