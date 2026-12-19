// The apps known to the API and the one chosen in the app switcher.
//
// The selection is an app id, or null for all apps. It is kept in
// localStorage, so it survives reloads. Api.get adds it to every analytics
// request, and Page reloads the page whenever it changes.
//
// Emits EVENTS.appsChanged with { apps, selected } after every refresh, and
// EVENTS.appSelected with { appId } when the user picks another app.
const Apps = (() => {
  let apps = [];
  let selectedId = localStorage.getItem(SELECTED_APP_STORAGE_KEY);

  function list() {
    return apps;
  }

  function selected() {
    return selectedId;
  }

  // Loads the list of apps. A selected app that is no longer in the list
  // (e.g. after connecting to another server) falls back to all apps.
  async function refresh() {
    const data = await Api.get(ENDPOINTS.apps, { forSelectedApp: false });
    apps = data.apps;
    if (selectedId !== null && !apps.includes(selectedId)) store(null);
    Events.emit(EVENTS.appsChanged, { apps, selected: selectedId });
  }

  // appId: one of list(), or null for all apps
  function select(appId) {
    if (appId === selectedId) return;
    store(appId);
    Events.emit(EVENTS.appSelected, { appId });
  }

  function store(appId) {
    selectedId = appId;
    if (appId === null) {
      localStorage.removeItem(SELECTED_APP_STORAGE_KEY);
    } else {
      localStorage.setItem(SELECTED_APP_STORAGE_KEY, appId);
    }
  }

  return { list, selected, refresh, select };
})();
