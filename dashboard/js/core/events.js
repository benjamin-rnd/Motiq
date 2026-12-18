// A tiny event bus on top of DOM events, so modules can react to each other
// without referencing each other: the settings dialog announces a change,
// and the theme, the page and the charts each pick up what concerns them.
// Event names are defined in EVENTS (constants.js).
const Events = (() => {
  function emit(name, detail = {}) {
    document.dispatchEvent(new CustomEvent(name, { detail }));
  }

  // Calls handler with the event's detail
  function on(name, handler) {
    document.addEventListener(name, (event) => handler(event.detail));
  }

  return { emit, on };
})();
