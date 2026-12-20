// <mq-app-switcher></mq-app-switcher>
//
// The title in the topbar, "Motiq - <app>", which opens a small menu to
// choose the app the dashboard shows (see Apps). While the API knows no
// apps (no app uses cross-app mode), it shows only the name, without a menu.
//
// The menu is a popover: the browser closes it on a click outside or Escape,
// and returns focus to the title. Arrow keys, Home and End move between the
// entries.
class AppSwitcherComponent extends Component {
  #trigger;
  #current;
  #menu;

  render() {
    this.innerHTML = `
      <span class="app-name app-switcher-name">${Dom.escapeHtml(APP.name)}</span>
      <button class="app-switcher-trigger" type="button" popovertarget="app-switcher-menu"
              aria-haspopup="menu" aria-expanded="false" title="Switch app" hidden>
        <span class="app-name">${Dom.escapeHtml(APP.name)}${Dom.escapeHtml(APP_TITLE_SEPARATOR)}<span class="app-switcher-current"></span></span>
        ${Dom.iconHtml('swap_vert')}
      </button>
      <div class="menu" id="app-switcher-menu" popover role="menu" aria-label="Switch app"></div>`;

    this.#trigger = this.querySelector('.app-switcher-trigger');
    this.#current = this.querySelector('.app-switcher-current');
    this.#menu = this.querySelector('.menu');

    Events.on(EVENTS.appsChanged, () => this.#update());
    Events.on(EVENTS.appSelected, () => this.#update());

    this.#menu.addEventListener('beforetoggle', (event) => {
      if (event.newState === 'open') this.#position();
    });
    this.#menu.addEventListener('toggle', (event) => {
      const open = event.newState === 'open';
      this.#trigger.setAttribute('aria-expanded', String(open));
      if (open) this.#focusItem(this.#checkedItem());
    });
    this.#menu.addEventListener('click', (event) => {
      const item = event.target.closest('.menu-item');
      if (!item) return;
      this.#menu.hidePopover();
      Apps.select(item.dataset.appId || null);
    });
    this.#menu.addEventListener('keydown', (event) => this.#onKeydown(event));

    // The menu stays where it opened, so it closes when the page moves
    window.addEventListener('scroll', () => this.#close(), { passive: true });
    window.addEventListener('resize', () => this.#close());

    this.#update();
  }

  #update() {
    const apps = Apps.list();
    const selected = Apps.selected();
    const hasApps = apps.length > 0;

    this.querySelector('.app-switcher-name').hidden = hasApps;
    this.#trigger.hidden = !hasApps;
    if (!hasApps) this.#close();

    this.#current.textContent = selected ?? ALL_APPS_LABEL;
    this.#menu.innerHTML = `
      ${AppSwitcherComponent.#itemHtml('', ALL_APPS_LABEL, selected === null)}
      <div class="menu-separator" role="separator"></div>
      ${apps.map((appId) => AppSwitcherComponent.#itemHtml(appId, appId, appId === selected)).join('')}`;
  }

  static #itemHtml(appId, label, checked) {
    return `
      <button class="menu-item" type="button" role="menuitemradio" aria-checked="${checked}"
              data-app-id="${Dom.escapeHtml(appId)}" tabindex="-1">
        ${Dom.iconHtml('check')}
        <span class="menu-item-label">${Dom.escapeHtml(label)}</span>
      </button>`;
  }

  // Below the title, aligned with its left edge
  #position() {
    const rect = this.#trigger.getBoundingClientRect();
    const offset = parseFloat(Dom.cssVar('--menu-offset')) || 0;
    this.#menu.style.top = `${rect.bottom + offset}px`;
    this.#menu.style.left = `${rect.left}px`;
  }

  #close() {
    if (this.#menu.matches(':popover-open')) this.#menu.hidePopover();
  }

  #items() {
    return [...this.#menu.querySelectorAll('.menu-item')];
  }

  #checkedItem() {
    return this.#menu.querySelector('.menu-item[aria-checked="true"]') ?? this.#items()[0];
  }

  #focusItem(item) {
    item?.focus();
  }

  #onKeydown(event) {
    const items = this.#items();
    const index = items.indexOf(document.activeElement);
    const targets = {
      ArrowDown: items[(index + 1) % items.length],
      ArrowUp:   items[(index - 1 + items.length) % items.length],
      Home:      items[0],
      End:       items[items.length - 1],
    };
    if (event.key === 'Tab') {
      this.#close();
      return;
    }
    if (!(event.key in targets)) return;
    event.preventDefault();
    this.#focusItem(targets[event.key]);
  }
}

AppSwitcherComponent.define('mq-app-switcher');
