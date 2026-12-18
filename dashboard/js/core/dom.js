// Small DOM helpers shared by components and pages
const Dom = (() => {
  function byId(id) {
    return document.getElementById(id);
  }

  // Passes data to the component with this id (see js/components/).
  // A missing element is reported but does not stop the rest of the page.
  function setData(id, data) {
    const element = byId(id);
    if (!element) {
      console.warn(`No element with id "${id}"`);
      return;
    }
    element.setData(data);
  }

  // Creates an element: el('span', { className: 'x', text: 'Hi' }, [child])
  function el(tag, { className, text, attrs = {} } = {}, children = []) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text != null) element.textContent = text;
    for (const [name, value] of Object.entries(attrs)) element.setAttribute(name, value);
    element.append(...children);
    return element;
  }

  // Escapes text for use inside an HTML template string
  function escapeHtml(text) {
    return String(text)
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;')
      .replaceAll("'", '&#39;');
  }

  // Markup for one of the SVG icons in ICON_DIR. Leave alt empty when the
  // icon sits next to a text label.
  function iconHtml(name, alt = '') {
    return `<img src="${ICON_DIR}/${name}.svg" alt="${escapeHtml(alt)}" class="icon" />`;
  }

  // Markup for a link that opens in a new tab
  function externalLinkHtml(href, text, className = 'link') {
    return `<a class="${className}" href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">${escapeHtml(text)}</a>`;
  }

  // The current value of a CSS custom property (design token), e.g. '--border'
  function cssVar(name, element = document.documentElement) {
    return getComputedStyle(element).getPropertyValue(name).trim();
  }

  return { byId, setData, el, escapeHtml, iconHtml, externalLinkHtml, cssVar };
})();
