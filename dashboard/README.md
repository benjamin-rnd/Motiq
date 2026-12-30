# Motiq dashboard

A static page with no build step: open `index.html` directly from disk. Chart.js is included in `vendor/`, so the page loads nothing from third parties.

To connect it to your API, see [the setup instructions](../README.md#2-dashboard) in the main README.

## Structure

```
index.html              Overview page: its layout, made of components
events.html             Event Explorer page: the custom events and their properties
config.js.example       Optional default connection (copy to config.js)
package.json            Pins the Chart.js version for Dependabot (nothing to install)
vendor/                 Third-party libraries, copied unchanged from their npm packages
assets/                 Fonts and icons, each folder with its license
css/
  main.css              Entry stylesheet: imports all others, in order
  base/                 Design tokens, reset, utility classes
  components/           One file per component (card, stat, chart, …)
  shell/                The frame shared by every page: layout, sidebar, topbar, dialogs
  pages/                Styles that only one page needs
js/
  core/                 Modules without markup: constants, settings, theme, API, …
  components/           Reusable components (<mq-card>, <mq-stat>, charts)
  shell/                Sidebar, topbar and dialogs as components
  pages/                One script per page: what to load and where to show it
```

### Why classic scripts

Pages opened from `file://` cannot load ES modules, so every file is a classic `<script>`. To keep the global scope tidy, each file defines exactly one global, named after the file: a module object (`Settings`, `Api`, `Charts`, …) or a component class. Load order matters and is set in `index.html`:

1. Run right away in `<head>`: `config.js`, `constants.js`, `events.js`, `settings.js` and `theme.js`. The theme is applied before the page renders.
2. Run with `defer`, in order: Chart.js, the other core modules, components, shell, and the page's own script last.

### Updating Chart.js

Dependabot bumps the version in `package.json`. The `dashboard-vendor.yml` workflow then commits the matching files to `vendor/chart.js/` in the same pull request. For a manual update, change the version in `package.json` and open a pull request from a branch of this repository. Do not edit the files in `vendor/` by hand.

## Design system

- **Tokens** (`css/base/tokens.css`) are the one place for colors, the chart palette, font sizes, spacing, radii and sizes. Use the variables, not literal values. Charts read their colors from the tokens too (`--chart-1`, `--chart-2`, …), so a palette change applies everywhere.
- **Constants** (`js/core/constants.js`) hold everything else that repeats or is likely to change: navigation entries, API endpoints, periods, settings options, links and event names.
- **Components** are custom elements with light DOM, so the global CSS styles them. They take their options as attributes and their data through `setData()`:

| Component | Attributes | `setData(…)` |
|---|---|---|
| `<mq-card>` | `label` | none (wraps its children; see `setNotice` below) |
| `<mq-stat>` | `period` (key of `PERIODS`) | formatted text |
| `<mq-donut-chart>` | `period`, `legend="scroll"`, `empty` | series |
| `<mq-bar-chart>` | `empty` | series |
| `<mq-column-chart>` | `compact` (no axes), `action` (what selecting columns does) | `{ labels, counts, titles, selected, onSelect }` |
| `<mq-context-list>` | none | `{ entries, matching, total, isFiltered }` |
| `<mq-app-switcher>` | none | none (reads `Apps`) |
| `<mq-period-picker>` | none | a period (see `Period`) |
| `<mq-event-list>` | none | `{ events, selected }` |
| `<mq-filter-bar>` | none | `{ filters, matching, total }` |
| `<mq-property>` | none | `{ property, filter }`, `property` being an entry of `properties` from the event details |
| `<mq-recent-events>` | none | `{ events, hasMore }` |

A **menu** (`css/components/menu.css`) is a small pull-down list opened as a popover, like the app switcher's. It has no component of its own: see the markup at the top of the stylesheet.

A chart that gets an empty series shows a text instead of the chart: its `empty` attribute, or `CHART_EMPTY_LABEL`. Set `empty` where "no data" means something more specific, such as "No user has accessibility features turned on". When the reason depends on the situation, pass `Charts.emptySeries(text)` instead, as the App Versions card does while all apps are selected.

When a load fails, `Page` shows a short **notice** in every card, such as "API not reachable", through the card's `setNotice(text)`. The next successful load removes it. The texts are in `LOAD_ERROR_NOTICES` (`constants.js`).

A **series** is `{ labels, values, absolutes }`, three parallel arrays of labels, percentages and counts. `Charts.series(breakdown, { keys, label, sort })` builds one from an API breakdown. `sort` is `true` for the largest share first, or a compare function for the keys, such as `Charts.newestVersionFirst`.

## Extending

**Add a card to a page:** put an `<mq-card>` with a component in the page's HTML, give the component an `id`, and pass it data in the page script:

```html
<mq-card label="Crashes today"><mq-stat id="stat-crashes"></mq-stat></mq-card>
```

```js
Dom.setData('stat-crashes', Format.number(data.crashes_today));
```

**Add a page** (e.g. `users.html`):

1. Copy `index.html`, set `<mq-sidebar active="users">`, and replace the contents of `<main>`.
2. Replace the last script with `js/pages/users.js`, which calls `Page.start({ async load() { … } })`. `Page` handles the first load, auto-refresh and reloads after settings changes.
3. Add or enable the entry in `NAV_ITEMS` (an entry without `href` is shown disabled).
4. Put any page-only styles in `css/pages/users.css` and import them in `css/main.css`.

**Add a component:** subclass `Component` in `js/components/`, implement `render()` (and `setData()` if it shows data), call `YourComponent.define('mq-your-name')`, add its styles to `css/components/` and `css/main.css`, and add its script to the pages.

**Apps:** `Apps` (`js/core/apps.js`) holds the apps the API knows and the one chosen in the app switcher (`null` means all apps). `Api.get` adds the choice as `?app_id=…` to every request, so pages need nothing for it; pass `{ forSelectedApp: false }` for a request that must cover all apps. `Page` refreshes the list before every load and reloads when the choice changes.

**Event Explorer:** `js/pages/events.js` holds what is selected (period, versions, event) and loads the data; its components only show data and report choices through `Events`. A **period** is `{ preset }` or `{ first, last }`, whole days in the browser's time zone, and `Period` (`js/core/period.js`) turns it into query parameters. How a property is shown comes from the API (`display`), so a new way to show one needs a change there and in `<mq-property>`. **Property filters** have the format of the API, `{ values }` or `{ min, max }`, and `PropertyFilter` (`js/core/property-filter.js`) creates and changes them. They belong to the selected event and are cleared when another event or app is selected.

**React to changes elsewhere:** modules talk through `Events` (see `EVENTS` in `constants.js`), e.g. `Events.on(EVENTS.themeChanged, …)`.
