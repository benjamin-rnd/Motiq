// Light and dark mode, set as data-theme on <html>. CSS picks its colors
// from that attribute (css/base/tokens.css).
//
// This script runs in <head>, before the page renders, so the page never
// flashes in the wrong theme. Emits EVENTS.themeChanged whenever the shown
// theme changes, so things drawn in JavaScript (charts) can follow.
const Theme = (() => {
  const darkSchemeQuery = window.matchMedia('(prefers-color-scheme: dark)');

  // 'light' or 'dark', as currently shown
  function current() {
    return document.documentElement.dataset.theme;
  }

  function resolve(theme) {
    if (theme === 'system') return darkSchemeQuery.matches ? 'dark' : 'light';
    return theme;
  }

  function apply() {
    const theme = resolve(Settings.read().theme);
    if (theme === current()) return;
    document.documentElement.dataset.theme = theme;
    Events.emit(EVENTS.themeChanged, { theme });
  }

  // Switches between light and dark explicitly, which also leaves "System"
  function toggle() {
    Settings.update({ theme: current() === 'dark' ? 'light' : 'dark' });
  }

  Events.on(EVENTS.settingsChanged, apply);
  darkSchemeQuery.addEventListener('change', () => {
    if (Settings.read().theme === 'system') apply();
  });
  apply();

  return { current, toggle };
})();
