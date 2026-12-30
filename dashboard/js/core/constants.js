// App-wide constants. Anything that appears in more than one place, or that
// someone might want to change, belongs here rather than in the code using it.
// Visual values (colors, sizes, spacing) live in css/base/tokens.css instead.

// MARK: App
const APP = {
  name:      'Motiq',
  tagline:   'Self-hosted, privacy-friendly analytics for iOS apps',
  copyright: '© 2026 Benjamin Arndt',
};

const LINKS = {
  repository:  'https://github.com/benjamin-rnd/Motiq',
  notices:     'https://github.com/benjamin-rnd/Motiq/blob/main/NOTICES',
  reportIssue: 'https://github.com/benjamin-rnd/Motiq/issues/new?template=bug_report.md',
  license:     'https://github.com/benjamin-rnd/Motiq/blob/main/LICENSE',
};

// MARK: Navigation
// The sidebar entries, top to bottom. A page marks itself as active with
// <mq-sidebar active="<id>">. Entries without href are shown disabled.
const NAV_ITEMS = [
  { id: 'overview', label: 'Overview',       icon: 'monitoring',    href: 'index.html' },
  { id: 'events',   label: 'Event Explorer', icon: 'manage_search', href: 'events.html' },
  { id: 'funnels',  label: 'Funnels',        icon: 'filter_alt' },
  { id: 'users',    label: 'Users',          icon: 'group' },
];

// Folder of the SVG icons, used as `${ICON_DIR}/${name}.svg`
const ICON_DIR = 'assets/icons';

// MARK: API
// Version of the API this dashboard is written for
const API_PREFIX = '/v1';

// Api.get adds the selected app (?app_id=…) to every analytics endpoint,
// so the paths here stay free of it. /health is the only unversioned one.
const ENDPOINTS = {
  health:          '/health',
  apps:            `${API_PREFIX}/analytics/apps`,
  activeUsers:     `${API_PREFIX}/analytics/users/active`,
  sessionsSummary: `${API_PREFIX}/analytics/sessions/summary`,
  newVsReturning:  (days) => `${API_PREFIX}/analytics/users/new-vs-returning?days=${days}`,
  devices:         `${API_PREFIX}/analytics/devices/breakdown`,
  appVersions:     `${API_PREFIX}/analytics/app-versions/breakdown`,
  environment:     `${API_PREFIX}/analytics/environment/breakdown`,
  events:          `${API_PREFIX}/analytics/events`,
  eventDetails:    `${API_PREFIX}/analytics/events/details`,
  recentEvents:    `${API_PREFIX}/analytics/events/recent`,
};

// For the connection test in the settings dialog
const CONNECTION_TIMEOUT_MS = 5000;

// For analytics requests, which may take a while on a large database
const REQUEST_TIMEOUT_MS = 30000;

// MARK: Apps
// The app switcher in the topbar. Choosing "all apps" sends no app_id, which
// also covers events from apps that do not use cross-app mode.
const ALL_APPS_LABEL = 'All apps';
const APP_TITLE_SEPARATOR = ' - ';

// MARK: Time periods
// Periods the analytics are shown for. `short` labels a value ("2.3 7d"),
// `label` explains it in tooltips and captions.
const PERIODS = {
  '7d':  { days: 7,  short: '7d',  label: 'Last 7 days' },
  '30d': { days: 30, short: '30d', label: 'Last 30 days' },
};

// MARK: Event Explorer
const DEFAULT_EVENT_PERIOD = '30d';

// Limits of a custom period, the same as in the API (api/event_queries.py)
const EARLIEST_DAY = '2000-01-01';
const MAX_PERIOD_DAYS = 3660;

// Shown for events tracked with an empty name, which the SDK allows
const EMPTY_EVENT_NAME = '(empty name)';

// How many recent events are loaded at a time, and the most the API sends at once
const RECENT_EVENTS_PAGE_SIZE = 10;
const RECENT_EVENTS_MAX_LIMIT = 100;

// How much of a property is shown before "Show more"
const PROPERTIES_SHOWN = 6;
const PROPERTY_VALUES_SHOWN = 5;
const CONTEXT_VALUES_SHOWN = 5;

// Names for the kinds of property values the API tells apart
const PROPERTY_KIND_LABELS = {
  text:    'Text',
  number:  'Number',
  boolean: 'Yes/No',
  nested:  'Nested',
  mixed:   'Mixed types',
  null:    'Empty',
};

// MARK: Settings
const STORAGE_KEYS = {
  baseUrl:        'motiq-base-url',
  apiKey:         'motiq-api-key',
  theme:          'motiq-theme',
  refreshSeconds: 'motiq-refresh-seconds',
};

// The app chosen in the app switcher. Not part of STORAGE_KEYS, which holds
// only what the settings dialog saves (Settings.write writes every key there).
const SELECTED_APP_STORAGE_KEY = 'motiq-selected-app';

// Theme choices in the settings dialog, keyed by their stored value
const THEME_OPTIONS = {
  light:  'Light',
  dark:   'Dark',
  system: 'System',
};

const REFRESH_OPTIONS = [
  { seconds: 0,    label: 'Never' },
  { seconds: 60,   label: 'Every minute' },
  { seconds: 300,  label: 'Every 5 minutes' },
  { seconds: 900,  label: 'Every 15 minutes' },
  { seconds: 1800, label: 'Every 30 minutes' },
];

// Defaults for settings that config.js does not provide
const DEFAULT_THEME = 'system';
const DEFAULT_REFRESH_SECONDS = 300;

// MARK: Events
// Names of the custom events modules use to talk to each other
// (see js/core/events.js). Each lists the detail it carries.
const EVENTS = {
  settingsChanged: 'motiq:settings-changed', // { previous, next }
  themeChanged:    'motiq:theme-changed',    // { theme: 'light' | 'dark' }
  openSettings:    'motiq:open-settings',    // { message? }
  openAbout:       'motiq:open-about',       // none
  appsChanged:     'motiq:apps-changed',     // { apps, selected }
  appSelected:     'motiq:app-selected',     // { appId } (null: all apps)
  eventSelected:   'motiq:event-selected',   // { name }
  periodSelected:  'motiq:period-selected',  // { period } (see js/core/period.js)
  moreRequested:   'motiq:more-requested',   // none (more recent events)
  filterChanged:   'motiq:filter-changed',   // { name, filter } (see js/core/property-filter.js; null: removed)
  filtersCleared:  'motiq:filters-cleared',  // none
};

// MARK: Display
// Shown in place of a value that is missing or not loaded yet
const PLACEHOLDER = '—';

// Shown in place of a chart without data. A chart's empty attribute
// replaces it with a text that fits the card.
const CHART_EMPTY_LABEL = 'No data yet';

// Shown in every card after a failed load (see Api.errorNotice). Keep them
// short, so they fit the narrow stat cards.
const LOAD_ERROR_NOTICES = {
  unreachable:   'API not reachable',
  invalidApiKey: 'Invalid API key',
  other:         'Could not load data',
};

// Labels the API sends in lowercase that need a special spelling
const LABEL_OVERRIDES = {
  wifi:       'WiFi',
  voice_over: 'VoiceOver',
};
