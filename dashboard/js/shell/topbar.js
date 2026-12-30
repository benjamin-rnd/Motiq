// <mq-topbar></mq-topbar>
//
// The bar at the top of every page: title with the app switcher, theme
// toggle and settings.
class TopbarComponent extends Component {
  render() {
    this.setAttribute('role', 'banner');
    this.innerHTML = `
      <div class="topbar-left">
        <mq-app-switcher></mq-app-switcher>
      </div>
      <div class="topbar-right">
        <button class="icon-btn" type="button" id="theme-toggle"></button>
        <button class="icon-btn" type="button" id="settings-open" title="Settings">
          ${Dom.iconHtml('settings', 'Settings')}
        </button>
      </div>`;

    this.querySelector('#theme-toggle').addEventListener('click', () => Theme.toggle());
    this.querySelector('#settings-open').addEventListener('click', () => Events.emit(EVENTS.openSettings));

    this.#updateThemeToggle();
    Events.on(EVENTS.themeChanged, () => this.#updateThemeToggle());
  }

  // The toggle shows the mode it switches to: a sun in dark mode, a moon in
  // light mode
  #updateThemeToggle() {
    const isDark = Theme.current() === 'dark';
    const label = isDark ? 'Switch to light mode' : 'Switch to dark mode';
    const button = this.querySelector('#theme-toggle');
    button.title = label;
    button.innerHTML = Dom.iconHtml(isDark ? 'light_mode' : 'dark_mode', label);
  }
}

TopbarComponent.define('mq-topbar');
