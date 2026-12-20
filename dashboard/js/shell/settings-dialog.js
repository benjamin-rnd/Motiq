// <mq-settings-dialog></mq-settings-dialog>
//
// The settings dialog: connection, theme and auto-refresh. Opens on
// EVENTS.openSettings ({ message? } shows a message under the connection
// test). Saving writes the settings; the modules that depend on them react
// to EVENTS.settingsChanged.
class SettingsDialogComponent extends Component {
  #dialog;
  #form;
  #baseUrlInput;
  #apiKeyInput;
  #keyVisibilityButton;
  #testButton;
  #testStatus;
  #refreshSelect;

  // Each test gets a number, so a slow answer to an older test is ignored
  #testRun = 0;

  render() {
    const themeOptions = Object.entries(THEME_OPTIONS).map(([value, label]) => `
      <label><input type="radio" name="theme" value="${value}" /><span>${Dom.escapeHtml(label)}</span></label>`).join('');
    const refreshOptions = REFRESH_OPTIONS.map(({ seconds, label }) => `
      <option value="${seconds}">${Dom.escapeHtml(label)}</option>`).join('');

    this.innerHTML = `
      <dialog class="dialog" aria-labelledby="settings-title">
        <form id="settings-form" method="dialog" novalidate>
          <h2 class="dialog-title" id="settings-title">Settings</h2>

          <section class="dialog-section">
            <h3 class="dialog-section-title overline">Connection</h3>

            <label class="field">
              <span class="field-label">Base URL</span>
              <input class="input" type="url" id="settings-base-url" placeholder="https://your-domain.com" autocomplete="off" spellcheck="false" />
            </label>

            <div class="field">
              <label class="field-label" for="settings-api-key">API key</label>
              <div class="input-group">
                <input class="input" type="password" id="settings-api-key" autocomplete="off" spellcheck="false" />
                <button class="btn btn--ghost" type="button" id="settings-key-visibility" aria-controls="settings-api-key">Show</button>
              </div>
            </div>

            <div class="connection-test">
              <button class="btn" type="button" id="settings-test">Test connection</button>
              <span class="status-message" id="settings-test-status" role="status"></span>
            </div>
          </section>

          <section class="dialog-section">
            <h3 class="dialog-section-title overline">Appearance</h3>
            <div class="field">
              <span class="field-label" id="settings-theme-label">Theme</span>
              <div class="segmented" role="radiogroup" aria-labelledby="settings-theme-label">${themeOptions}
              </div>
            </div>
          </section>

          <section class="dialog-section">
            <h3 class="dialog-section-title overline">Data</h3>
            <label class="field">
              <span class="field-label">Auto-refresh</span>
              <select class="input" id="settings-refresh">${refreshOptions}
              </select>
            </label>
          </section>

          <div class="dialog-actions">
            <button class="btn btn--ghost" type="button" id="settings-reset" title="Fill in the default values. Nothing changes until you save.">Reset to defaults</button>
            <div class="dialog-actions-right">
              <button class="btn" type="button" id="settings-cancel">Cancel</button>
              <button class="btn btn--primary" type="submit">Save</button>
            </div>
          </div>
        </form>
      </dialog>`;

    this.#dialog = this.querySelector('dialog');
    this.#form = this.querySelector('#settings-form');
    this.#baseUrlInput = this.querySelector('#settings-base-url');
    this.#apiKeyInput = this.querySelector('#settings-api-key');
    this.#keyVisibilityButton = this.querySelector('#settings-key-visibility');
    this.#testButton = this.querySelector('#settings-test');
    this.#testStatus = this.querySelector('#settings-test-status');
    this.#refreshSelect = this.querySelector('#settings-refresh');

    this.#bindEvents();
  }

  open(message = '') {
    this.#fill(Settings.read());
    this.#setKeyVisible(false);
    this.#dialog.showModal();
    this.#showStatus(message);
  }

  #bindEvents() {
    Events.on(EVENTS.openSettings, ({ message } = {}) => this.open(message));

    this.querySelector('#settings-cancel').addEventListener('click', () => this.#dialog.close());

    this.querySelector('#settings-reset').addEventListener('click', () => {
      this.#fill(Settings.defaults());
      this.#showStatus('Defaults filled in. Save to apply them.');
    });

    this.#keyVisibilityButton.addEventListener('click', () => {
      this.#setKeyVisible(this.#apiKeyInput.type === 'password');
    });

    // A test result no longer applies once the values it tested change
    for (const input of [this.#baseUrlInput, this.#apiKeyInput]) {
      input.addEventListener('input', () => {
        this.#testRun++;
        this.#showStatus('');
      });
    }

    this.#testButton.addEventListener('click', () => this.#testConnection());
    this.#form.addEventListener('submit', (event) => {
      event.preventDefault();
      this.#save();
    });
  }

  #fill(settings) {
    this.#baseUrlInput.value = settings.baseUrl;
    this.#apiKeyInput.value = settings.apiKey;
    this.#form.elements.theme.value = settings.theme;
    const refresh = String(settings.refreshSeconds);
    const known = [...this.#refreshSelect.options].some((option) => option.value === refresh);
    this.#refreshSelect.value = known ? refresh : String(DEFAULT_REFRESH_SECONDS);
    this.#testRun++;
    this.#showStatus('');
  }

  #showStatus(message, state = null) {
    this.#testStatus.textContent = message;
    this.#testStatus.classList.toggle('is-ok', state === 'ok');
    this.#testStatus.classList.toggle('is-error', state === 'error');
  }

  #setKeyVisible(visible) {
    this.#apiKeyInput.type = visible ? 'text' : 'password';
    this.#keyVisibilityButton.textContent = visible ? 'Hide' : 'Show';
  }

  async #testConnection() {
    const run = ++this.#testRun;
    this.#testButton.disabled = true;
    this.#showStatus('Testing…');
    const result = await Api.testConnection(this.#baseUrlInput.value, this.#apiKeyInput.value.trim());
    this.#testButton.disabled = false;
    if (run !== this.#testRun) return;
    this.#showStatus(result.message, result.ok ? 'ok' : 'error');
  }

  #save() {
    const baseUrl = Settings.normalizeBaseUrl(this.#baseUrlInput.value);
    if (baseUrl !== '' && !/^https?:\/\/\S+$/i.test(baseUrl)) {
      this.#showStatus('The base URL must start with http:// or https://.', 'error');
      this.#baseUrlInput.focus();
      return;
    }

    Settings.write({
      baseUrl,
      apiKey:         this.#apiKeyInput.value.trim(),
      theme:          this.#form.elements.theme.value,
      refreshSeconds: Number(this.#refreshSelect.value),
    });
    this.#dialog.close();
  }
}

SettingsDialogComponent.define('mq-settings-dialog');
