// Shared Chart.js plumbing for the chart components: drawing and redrawing,
// colors from the design tokens, theme changes, and the data format.
//
// Chart data ("series") is always three parallel arrays:
//   { labels: ['iPhone 15', …], values: [42.5, …], absolutes: [17, …] }
// where values are percentages and absolutes the counts behind them.
const Charts = (() => {
  // Every chart drawn, keyed by its canvas, with the function that recolors
  // it after a theme change
  const drawn = new Map();

  // MARK: Colors
  // The chart palette from the --chart-1, --chart-2, … tokens
  function paletteTokens() {
    const tokens = [];
    for (let i = 1; Dom.cssVar(`--chart-${i}`) !== ''; i++) tokens.push(`--chart-${i}`);
    return tokens;
  }

  // n colors from the front of the palette, repeating if it runs out
  function palette(n) {
    const tokens = paletteTokens();
    return Array.from({ length: n }, (_, i) => Dom.cssVar(tokens[i % tokens.length]));
  }

  // The same colors as CSS values, for HTML next to a chart (legends), so
  // they follow the theme on their own
  function paletteCssVars(n) {
    const tokens = paletteTokens();
    return Array.from({ length: n }, (_, i) => `var(${tokens[i % tokens.length]})`);
  }

  // Colors for axes and labels in the current theme
  function themeColors() {
    return {
      text: Dom.cssVar('--text-secondary'),
      grid: Dom.cssVar('--border'),
    };
  }

  // MARK: Drawing
  // Draws a chart on the canvas. A canvas holds one chart only, so the one
  // drawn there before is replaced. Only the first drawing animates, so a
  // refresh does not replay the animation.
  // applyTheme(chart, themeColors()) recolors the chart after a theme change.
  function draw(canvas, config, applyTheme = null) {
    const previous = drawn.get(canvas);
    if (previous) {
      previous.chart.destroy();
      config.options = { ...config.options, animation: false };
    }
    Chart.defaults.font.family = Dom.cssVar('--font');
    const chart = new Chart(canvas, config);
    drawn.set(canvas, { chart, applyTheme });
    return chart;
  }

  // Removes the chart drawn on the canvas, if any. The next draw there
  // animates again, like a first drawing.
  function clear(canvas) {
    drawn.get(canvas)?.chart.destroy();
    drawn.delete(canvas);
  }

  // The element a chart component shows instead of a chart without data.
  // Starts hidden; showEmpty fills in its text.
  function emptyState() {
    const element = Dom.el('p', { className: 'chart-empty' });
    element.hidden = true;
    return element;
  }

  // Shows the empty state of a component for an empty series, with the
  // series' own text (see emptySeries), the component's empty attribute,
  // or CHART_EMPTY_LABEL
  function showEmpty(element, component, series) {
    element.textContent = series.empty ?? component.getAttribute('empty') ?? CHART_EMPTY_LABEL;
  }

  // True for a series with nothing to show
  function isEmpty({ labels }) {
    return labels.length === 0;
  }

  // A series without data that explains why, e.g. when data only exists
  // for a single app: Charts.emptySeries('Select an app to see …')
  function emptySeries(text) {
    return { labels: [], values: [], absolutes: [], empty: text };
  }

  Events.on(EVENTS.themeChanged, () => {
    const colors = themeColors();
    for (const { chart, applyTheme } of drawn.values()) {
      if (!applyTheme) continue;
      applyTheme(chart, colors);
      chart.update('none');
    }
  });

  // MARK: Data
  // Turns an API breakdown ({ percentage: { key: pct }, absolute: { key: n } })
  // into a series.
  //   keys:  which keys to show, in this order (default: all, as sent).
  //          Keys the API did not send are left out, so a breakdown without
  //          data gives an empty series
  //   label: turns a key into its label (default: the key itself)
  //   sort:  true for largest share first, or a compare function for keys
  //          (e.g. Charts.newestVersionFirst)
  function series(breakdown, { keys = Object.keys(breakdown.percentage), label = (key) => key, sort = false } = {}) {
    const rows = keys.filter((key) => key in breakdown.percentage).map((key) => ({
      key,
      label:    label(key),
      value:    breakdown.percentage[key],
      absolute: breakdown.absolute?.[key] ?? null,
    }));
    if (typeof sort === 'function') rows.sort((a, b) => sort(a.key, b.key));
    else if (sort) rows.sort((a, b) => b.value - a.value);
    return {
      labels:    rows.map((row) => row.label),
      values:    rows.map((row) => row.value),
      absolutes: rows.map((row) => row.absolute),
    };
  }

  // Compares version numbers part by part, so '3.10.0' comes before '3.9.1'
  function newestVersionFirst(a, b) {
    return b.localeCompare(a, 'en', { numeric: true });
  }

  // Tooltip line for a series value: " 42.5% (17)"
  function percentTooltip(absolutes) {
    return (ctx) => {
      const absolute = absolutes[ctx.dataIndex];
      return absolute != null ? ` ${ctx.raw}% (${absolute})` : ` ${ctx.raw}%`;
    };
  }

  return { palette, paletteCssVars, themeColors, draw, clear, emptyState, showEmpty, isEmpty, emptySeries, series, newestVersionFirst, percentTooltip };
})();
