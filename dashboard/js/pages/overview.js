// Overview page (index.html): fetches the analytics and passes them to the
// components declared in the page's HTML, by their ids.

// Shown in this order, with these labels
const NEW_VS_RETURNING_LABELS = {
  returning_users: 'Returning',
  new_users:       'New',
};

Page.start({
  async load() {
    const [users, sessions, nvr7, nvr30, devices, appVersions, environment] = await Promise.all([
      Api.get(ENDPOINTS.activeUsers),
      Api.get(ENDPOINTS.sessionsSummary),
      Api.get(ENDPOINTS.newVsReturning(PERIODS['7d'].days)),
      Api.get(ENDPOINTS.newVsReturning(PERIODS['30d'].days)),
      Api.get(ENDPOINTS.devices),
      Api.get(ENDPOINTS.appVersions),
      Api.get(ENDPOINTS.environment),
    ]);

    // MARK: Usage
    Dom.setData('stat-dau',      Format.number(users.dau));
    Dom.setData('stat-mau',      Format.number(users.mau));
    Dom.setData('stat-sessions', Format.number(sessions.sessions_today));
    Dom.setData('stat-spd-7d',   Format.decimal(sessions.avg_sessions_last_7d));
    Dom.setData('stat-spd-30d',  Format.decimal(sessions.avg_sessions_last_30d));
    Dom.setData('stat-duration', Format.duration(sessions.avg_duration_per_session_30d));

    const newVsReturning = {
      keys:  Object.keys(NEW_VS_RETURNING_LABELS),
      label: (key) => NEW_VS_RETURNING_LABELS[key],
    };
    Dom.setData('chart-nvr-7d',  Charts.series(nvr7,  newVsReturning));
    Dom.setData('chart-nvr-30d', Charts.series(nvr30, newVsReturning));

    // MARK: Devices & Environment
    // Sorted by share, so the most common entries come first
    Dom.setData('chart-devices',       Charts.series(devices, { sort: true }));
    Dom.setData('chart-app-versions',  Charts.series(appVersions, { sort: Charts.newestVersionFirst }));
    Dom.setData('chart-os',            Charts.series(environment.os_version, { sort: true }));
    Dom.setData('chart-color-scheme',  Charts.series(environment.color_scheme, { label: Format.label }));
    Dom.setData('chart-orientation',   Charts.series(environment.orientation, { label: Format.label }));
    Dom.setData('chart-connectivity',  Charts.series(environment.connectivity, { label: Format.label }));
    Dom.setData('chart-accessibility', Charts.series(environment.accessibility_features, { label: Format.label, sort: true }));
  },
});
