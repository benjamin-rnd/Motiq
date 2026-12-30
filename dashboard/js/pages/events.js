// Event Explorer page (events.html): the custom events of the chosen period
// and versions, and the details of the one selected in the list.
const EventsPage = (() => {
  const state = {
    period: { preset: DEFAULT_EVENT_PERIOD },
    appVersion: '',
    osVersion: '',
    selected: null, // name of the event
    filters: new Map(), // of the properties of the selected event, by name
    recent: [],     // the recent events loaded so far
    showAllProperties: false,
  };

  // The property components on display, by property name. They are kept while
  // their event stays selected, so a refresh does not collapse or animate them.
  let propertyCards = new Map();
  let details = null;

  // Changes with every selection, so late answers to older ones are ignored
  let selectionId = 0;

  // MARK: Loading
  function scopeParams() {
    return { ...Period.params(state.period), app_version: state.appVersion || null, os_version: state.osVersion || null };
  }

  function eventParams() {
    const { filters } = state;
    return {
      ...scopeParams(),
      event_name: state.selected,
      properties: filters.size > 0 ? JSON.stringify(Object.fromEntries(filters)) : null,
    };
  }

  async function load() {
    // The API has no app versions for all apps together
    if (Apps.selected() === null) state.appVersion = '';

    const { events, filter_options: options } = await Api.get(ENDPOINTS.events, { params: scopeParams() });
    showVersionOptions(options);

    if (!events.some(({ name }) => name === state.selected)) select(events[0]?.name ?? null);
    Dom.setData('event-list', { events, selected: state.selected });
    Dom.byId('event-details').hidden = state.selected === null;
    Dom.byId('no-events').hidden = state.selected !== null;
    if (state.selected === null) {
      showNoEvents();
      return;
    }

    // A refresh loads as many recent events as are shown
    const limit = Math.min(Math.max(state.recent.length, RECENT_EVENTS_PAGE_SIZE), RECENT_EVENTS_MAX_LIMIT);
    const [loadedDetails, recent] = await Promise.all([
      Api.get(ENDPOINTS.eventDetails, { params: eventParams() }),
      Api.get(ENDPOINTS.recentEvents, { params: { ...eventParams(), limit } }),
    ]);
    details = loadedDetails;
    showDetails();
    state.recent = recent.events;
    Dom.setData('recent-events', { events: state.recent, hasMore: recent.has_more });
  }

  async function loadMore() {
    const id = selectionId;
    const previous = state.recent;
    const params = { ...eventParams(), limit: RECENT_EVENTS_PAGE_SIZE, before: previous.at(-1)?.event_id };
    try {
      const { events, has_more: hasMore } = await Api.get(ENDPOINTS.recentEvents, { params });
      if (id !== selectionId || previous !== state.recent) return;
      state.recent = [...previous, ...events];
      Dom.setData('recent-events', { events: state.recent, hasMore });
    } catch (err) {
      console.error('Failed to load more events:', err);
      if (id === selectionId) Dom.byId('recent-events').setLoadFailed();
    }
  }

  // Reloads for a new selection and dims the outdated details until then
  async function reload() {
    const id = ++selectionId;
    state.recent = [];
    const main = Dom.byId('event-details');
    main.classList.add('is-loading');
    await page.reload({ fresh: true });
    if (id === selectionId) main.classList.remove('is-loading');
  }

  function select(name) {
    state.selected = name;
    state.recent = [];
    state.showAllProperties = false;
    state.filters.clear();
    for (const { card } of propertyCards.values()) card.remove();
    propertyCards = new Map();
  }

  // MARK: Details
  function showDetails() {
    Dom.byId('event-name').textContent = state.selected || EMPTY_EVENT_NAME;
    Dom.byId('event-last-seen').textContent = `Last event on ${Format.dateTime(new Date(details.last_event_at))}`;

    Dom.setData('stat-events', Format.number(details.matching));
    Dom.setData('stat-users', Format.number(details.users));
    Dom.setData('stat-per-session', details.sessions > 0 ? Format.decimal(details.matching / details.sessions) : null);

    showFilters();
    showTimeline(details.timeline);
    showProperties();
    showContext();
  }

  // isLoading: the details on display do not match the filters yet
  function showFilters({ isLoading = false } = {}) {
    Dom.setData('filters', { filters: state.filters, matching: isLoading ? null : details.matching, total: details.total });
  }

  function showTimeline({ unit, buckets }) {
    Dom.byId('card-timeline').setLabel(`Events per ${Format.label(unit)}`);
    const counts = buckets.map(({ count }) => count);

    if (unit === 'hour') {
      // '2026-12-03T14:00:00+01:00' is already in the time zone of the browser
      Dom.setData('chart-timeline', { labels: buckets.map(({ start }) => start.slice(11, 16)), counts });
      return;
    }

    const { last } = Period.range(state.period);
    const days = buckets.map(({ start }) => Period.fromIso(start));
    const lastDays = days.map((_, index) => (days[index + 1] ? Period.addDays(days[index + 1], -1) : last));
    Dom.setData('chart-timeline', {
      labels: days.map(Format.day),
      counts,
      titles: days.map((first, index) => Period.label({ first, last: lastDays[index] })),
      // Zooms in; a single day is shown by hour
      onSelect: (from, to) => setPeriod({ first: days[from], last: lastDays[to] }),
    });
  }

  function showProperties() {
    const { properties } = details;
    const shown = state.showAllProperties ? properties : properties.slice(0, PROPERTIES_SHOWN);

    Dom.byId('properties-title').textContent = properties.length > 0 ? `Properties (${properties.length})` : 'Properties';
    Dom.byId('no-properties').hidden = properties.length > 0;

    const grid = Dom.byId('properties');
    const names = new Set(shown.map(({ name }) => name));
    for (const [name, { card }] of propertyCards) {
      if (names.has(name)) continue;
      card.remove();
      propertyCards.delete(name);
    }
    shown.forEach((property, index) => {
      if (!propertyCards.has(property.name)) {
        const component = Dom.el('mq-property');
        propertyCards.set(property.name, { card: Dom.el('mq-card', {}, [component]), component });
      }
      const { card, component } = propertyCards.get(property.name);
      if (grid.children[index] !== card) grid.insertBefore(card, grid.children[index] ?? null);
      component.setData({ property, filter: state.filters.get(property.name) ?? null });
    });

    const button = Dom.byId('show-all-properties');
    button.hidden = shown.length === properties.length;
    button.textContent = `Show all ${properties.length} properties`;
  }

  function showContext() {
    const { context, matching, total } = details;
    const isFiltered = state.filters.size > 0;
    Dom.byId('context').hidden = matching === 0;
    Dom.byId('context-note').hidden = !isFiltered;
    Dom.byId('context-note').textContent = `Share among the ${Format.count(matching, 'matching event')} vs. all ${Format.number(total)}`;

    // The API has no app versions for all apps together
    Dom.byId('card-app-versions').hidden = !context.app_version;
    for (const [id, entries] of [
      ['context-devices', context.device_model],
      ['context-os-versions', context.os_version],
      ['context-app-versions', context.app_version ?? []],
    ]) {
      Dom.setData(id, { entries, matching, total, isFiltered });
    }
  }

  function showNoEvents() {
    const isFiltered = state.appVersion !== '' || state.osVersion !== '';
    Dom.byId('no-events-title').textContent = isFiltered ? 'No events for these versions' : 'No custom events in this period';
    Dom.byId('no-events-help').hidden = isFiltered;
  }

  // MARK: Version filters
  function showVersionOptions({ app_version: appVersions, os_version: osVersions }) {
    fillSelect('filter-app-version', 'All app versions', appVersions, state.appVersion);
    fillSelect('filter-os-version', 'All OS versions', osVersions, state.osVersion);

    const isForAllApps = Apps.selected() === null;
    const select = Dom.byId('filter-app-version');
    select.disabled = isForAllApps;
    select.title = isForAllApps ? 'Select an app in the title to filter by its versions' : '';
  }

  // The chosen version stays available even if the period has no session with it
  function fillSelect(id, allLabel, versions, chosen) {
    const options = [...new Set(chosen === '' ? versions : [...versions, chosen])].sort(Charts.newestVersionFirst);
    const select = Dom.byId(id);
    select.replaceChildren(new Option(allLabel, ''), ...options.map((version) => new Option(version, version)));
    select.value = chosen;
    select.classList.toggle('is-active', chosen !== '');
  }

  // MARK: Changes
  function setPeriod(period) {
    state.period = period;
    Dom.setData('period', period);
    reload();
  }

  // Shows the new filters right away; the numbers follow once they are loaded
  function applyFilters() {
    showFilters({ isLoading: true });
    showProperties();
    reload();
  }

  // MARK: Start
  for (const [id, key] of [['filter-app-version', 'appVersion'], ['filter-os-version', 'osVersion']]) {
    Dom.byId(id).addEventListener('change', (event) => {
      state[key] = event.target.value;
      reload();
    });
  }
  Dom.byId('show-all-properties').addEventListener('click', () => {
    state.showAllProperties = true;
    showProperties();
  });
  Events.on(EVENTS.periodSelected, ({ period }) => setPeriod(period));
  Events.on(EVENTS.filterChanged, ({ name, filter }) => {
    if (filter === null) state.filters.delete(name);
    else state.filters.set(name, filter);
    applyFilters();
  });
  Events.on(EVENTS.filtersCleared, () => {
    state.filters.clear();
    applyFilters();
  });
  Events.on(EVENTS.eventSelected, ({ name }) => {
    select(name);
    reload();
  });
  Events.on(EVENTS.moreRequested, loadMore);
  // Page reloads by itself when another app is chosen
  Events.on(EVENTS.appSelected, () => {
    selectionId++;
    state.appVersion = '';
    state.recent = [];
    state.filters.clear();
  });

  Dom.setData('period', state.period);
  const page = Page.start({ load });

  return { reload };
})();
