// <mq-sidebar active="overview"></mq-sidebar>
//
// The navigation on the left of every page, built from NAV_ITEMS.
//   active: id of the NAV_ITEMS entry of the current page
//   collapsed: set while the sidebar shows icons only (toggled by the user)
class SidebarComponent extends Component {
  render() {
    const active = this.getAttribute('active');

    this.innerHTML = `
      <nav class="sidebar-nav">
        <button class="sidebar-toggle icon-btn" type="button" id="sidebar-toggle"
                title="Collapse sidebar" aria-expanded="true">
          ${Dom.iconHtml('menu', 'Menu')}
        </button>

        <ul class="nav-list">
          ${NAV_ITEMS.map((item) => `<li>${SidebarComponent.#navItemHtml(item, item.id === active)}</li>`).join('')}
        </ul>

        <ul class="nav-list nav-list--bottom">
          <li>
            <button type="button" class="nav-item" id="about-open">
              ${Dom.iconHtml('info')}
              <span class="nav-label">About</span>
            </button>
          </li>
        </ul>
      </nav>`;

    const toggle = this.querySelector('#sidebar-toggle');
    toggle.addEventListener('click', () => {
      const collapsed = this.toggleAttribute('collapsed');
      toggle.setAttribute('aria-expanded', String(!collapsed));
      toggle.title = collapsed ? 'Expand sidebar' : 'Collapse sidebar';
    });

    this.querySelector('#about-open').addEventListener('click', () => Events.emit(EVENTS.openAbout));
  }

  // An entry without href is a page that does not exist yet
  static #navItemHtml({ label, icon, href }, isActive) {
    const classes = ['nav-item', isActive && 'active', !href && 'disabled'].filter(Boolean).join(' ');
    const attrs = href
      ? `href="${Dom.escapeHtml(href)}"${isActive ? ' aria-current="page"' : ''}`
      : 'aria-disabled="true"';
    return `
      <a class="${classes}" ${attrs}>
        ${Dom.iconHtml(icon)}
        <span class="nav-label">${Dom.escapeHtml(label)}</span>
      </a>`;
  }
}

SidebarComponent.define('mq-sidebar');
