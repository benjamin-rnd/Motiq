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
        <button class="icon-btn" type="button" id="theme-toggle" title="Toggle dark mode">
          ${Dom.iconHtml('dark_mode', 'Toggle dark mode')}
        </button>
        <button class="icon-btn" type="button" id="settings-open" title="Settings">
          ${Dom.iconHtml('settings', 'Settings')}
        </button>
      </div>`;

    this.querySelector('#theme-toggle').addEventListener('click', () => Theme.toggle());
    this.querySelector('#settings-open').addEventListener('click', () => Events.emit(EVENTS.openSettings));
  }
}

TopbarComponent.define('mq-topbar');
