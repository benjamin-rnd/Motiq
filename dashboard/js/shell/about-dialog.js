// <mq-about-dialog></mq-about-dialog>
//
// General information about Motiq and the connected API. Opens on
// EVENTS.openAbout.
class AboutDialogComponent extends Component {
  #dialog;
  #version;
  #server;

  // Each opening gets a number, so a slow answer from an earlier one is ignored
  #run = 0;

  render() {
    this.innerHTML = `
      <dialog class="dialog" aria-labelledby="about-title">
        <h2 class="about-title" id="about-title">${Dom.escapeHtml(APP.name)}</h2>
        <p class="about-tagline">${Dom.escapeHtml(APP.tagline)}</p>

        <dl class="dialog-section about-details">
          <div>
            <dt>API version</dt>
            <dd id="about-version">${PLACEHOLDER}</dd>
          </div>
          <div>
            <dt>Connected to</dt>
            <dd id="about-server">${PLACEHOLDER}</dd>
          </div>
        </dl>

        <ul class="dialog-section about-links">
          <li>${Dom.externalLinkHtml(LINKS.repository, 'GitHub repository')}</li>
          <li>${Dom.externalLinkHtml(LINKS.notices, 'Third-party notices')}</li>
          <li>${Dom.externalLinkHtml(LINKS.reportIssue, 'Report an issue')}</li>
        </ul>

        <form class="dialog-actions" method="dialog">
          <p class="about-legal">
            ${Dom.escapeHtml(APP.copyright)} ·
            ${Dom.externalLinkHtml(LINKS.license, 'MIT License')}
          </p>
          <button class="btn" type="submit" autofocus>Close</button>
        </form>
      </dialog>`;

    this.#dialog = this.querySelector('dialog');
    this.#version = this.querySelector('#about-version');
    this.#server = this.querySelector('#about-server');

    Events.on(EVENTS.openAbout, () => this.open());
  }

  open() {
    const baseUrl = Settings.normalizeBaseUrl(Settings.read().baseUrl);
    this.#server.textContent = baseUrl || 'Not configured';
    this.#server.title = baseUrl;
    this.#dialog.showModal();
    this.#loadApiVersion();
  }

  // The version comes from the API's /health endpoint, which reads it from
  // api/pyproject.toml. The dashboard cannot read that file itself: pages
  // opened from file:// may not fetch other local files.
  async #loadApiVersion() {
    const run = ++this.#run;
    if (!Settings.isConnectionConfigured()) {
      this.#version.textContent = 'Not connected';
      return;
    }
    this.#version.textContent = 'Loading…';
    let text;
    try {
      const health = await Api.get(ENDPOINTS.health);
      text = health.version ?? 'Unknown';
    } catch {
      text = 'Unavailable';
    }
    if (run === this.#run) this.#version.textContent = text;
  }
}

AboutDialogComponent.define('mq-about-dialog');
