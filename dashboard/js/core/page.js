// Runs a dashboard page: a page only says how to load and show its data,
// and this module decides when. It loads
//   - right away, or opens the settings dialog if no connection is set up,
//   - on every auto-refresh tick (skipped while the tab is hidden; a missed
//     refresh runs as soon as the tab is visible again),
//   - whenever the connection settings change,
//   - whenever another app is chosen in the app switcher.
// Before each load it refreshes the list of apps (see Apps), so load() always
// runs for an app that exists.
// If a load fails, every card shows a short notice instead of its content
// until the next successful load.
//
// Usage, in the page's script (loaded last, see index.html):
//   Page.start({ async load() { …fetch with Api.get, show with Dom.setData… } });
const Page = (() => {
  function start({ load }) {
    let inFlight = null;
    let queued = null;
    let lastLoadedAt = 0;
    let refreshTimer = null;

    // Overlapping calls (a refresh tick while a load runs) share one load.
    // A call that must see newer state (another app, other settings) passes
    // fresh: true and runs once more after the current load.
    function reload({ fresh = false } = {}) {
      if (inFlight && fresh) {
        queued ??= inFlight.then(() => {
          queued = null;
          return reload();
        });
        return queued;
      }
      inFlight ??= run().finally(() => {
        inFlight = null;
      });
      return inFlight;
    }

    async function run() {
      if (!Settings.isConnectionConfigured()) return;
      try {
        await Apps.refresh();
        await load();
        lastLoadedAt = Date.now();
        setCardNotices(null);
      } catch (err) {
        console.error('Failed to load page data:', err);
        setCardNotices(Api.errorNotice(err));
      }
    }

    function setCardNotices(text) {
      for (const card of document.querySelectorAll('mq-card')) card.setNotice(text);
    }

    function refreshIntervalMs() {
      return Settings.read().refreshSeconds * 1000;
    }

    function scheduleRefresh() {
      clearInterval(refreshTimer);
      refreshTimer = null;
      const interval = refreshIntervalMs();
      if (interval === 0) return;
      refreshTimer = setInterval(() => {
        if (!document.hidden) reload();
      }, interval);
    }

    document.addEventListener('visibilitychange', () => {
      const interval = refreshIntervalMs();
      if (document.hidden || interval === 0 || lastLoadedAt === 0) return;
      if (Date.now() - lastLoadedAt >= interval) reload();
    });

    Events.on(EVENTS.settingsChanged, ({ previous, next }) => {
      if (previous.refreshSeconds !== next.refreshSeconds) scheduleRefresh();
      if (Settings.isConnectionChanged(previous, next)) reload({ fresh: true });
    });

    Events.on(EVENTS.appSelected, () => reload({ fresh: true }));

    if (Settings.isConnectionConfigured()) {
      reload();
    } else {
      Events.emit(EVENTS.openSettings, { message: 'Enter the base URL and API key of your Motiq API.' });
    }
    scheduleRefresh();

    return { reload };
  }

  return { start };
})();
