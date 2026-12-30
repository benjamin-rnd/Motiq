// <mq-period-picker id="period"></mq-period-picker>
//
// Chooses the period of a page: one of PERIODS, or "Custom", which opens a
// calendar below its button. Choosing emits EVENTS.periodSelected with
// { period } (see js/core/period.js); a custom period counts only after Apply.
//
// setData(period): the period to show as chosen
class PeriodPickerComponent extends Component {
  static CUSTOM = 'custom';
  static WEEKDAYS = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'];
  static WINDOW_MARGIN = 8;     // px to the edges of a narrow window
  static REOPEN_DELAY_MS = 250; // see #open

  #period = { preset: DEFAULT_EVENT_PERIOD };
  #customRadio;
  #customLabel;
  #popover;
  #inputs;
  #month;
  #days;
  #length;
  #apply;
  #closedAt = 0;

  // The choice in the open calendar. `last` is null until the second click;
  // `month` is the first day of the month on display.
  #draft = { first: null, last: null, month: null };

  render() {
    const option = (value, label) => `
      <label><input type="radio" name="period" value="${value}" /><span>${label}</span></label>`;

    this.innerHTML = `
      <div class="segmented" role="radiogroup" aria-label="Period">
        ${Object.entries(PERIODS).map(([key, { days }]) => option(key, `${days} days`)).join('')}
        ${option(PeriodPickerComponent.CUSTOM, 'Custom')}
      </div>
      <div class="menu period-popover" popover role="dialog" aria-label="Custom period">
        <div class="period-fields">
          <label class="field"><span class="field-label">From</span><input class="input" type="date" name="first" /></label>
          <label class="field"><span class="field-label">To</span><input class="input" type="date" name="last" /></label>
        </div>
        <div class="period-month">
          <button class="icon-btn period-previous" type="button" aria-label="Previous month"></button>
          <span class="period-month-label" aria-live="polite"></span>
          <button class="icon-btn period-next" type="button" aria-label="Next month"></button>
        </div>
        <div class="period-days"></div>
        <div class="period-actions">
          <span class="period-length"></span>
          <button class="btn btn--ghost period-cancel" type="button">Cancel</button>
          <button class="btn btn--primary period-apply" type="button">Apply</button>
        </div>
      </div>`;

    this.#customRadio = this.querySelector(`input[value="${PeriodPickerComponent.CUSTOM}"]`);
    this.#customLabel = this.#customRadio.nextElementSibling;
    this.#popover = this.querySelector('.period-popover');
    this.#inputs = { first: this.querySelector('[name="first"]'), last: this.querySelector('[name="last"]') };
    this.#month = this.querySelector('.period-month-label');
    this.#days = this.querySelector('.period-days');
    this.#length = this.querySelector('.period-length');
    this.#apply = this.querySelector('.period-apply');

    for (const radio of this.querySelectorAll('[name="period"]')) {
      if (radio === this.#customRadio) radio.addEventListener('click', () => this.#open());
      else radio.addEventListener('change', () => this.#select({ preset: radio.value }));
    }
    for (const [field, input] of Object.entries(this.#inputs)) {
      input.addEventListener('input', () => this.#onInput(field, input));
    }
    this.querySelector('.period-previous').addEventListener('click', () => this.#showMonth(-1));
    this.querySelector('.period-next').addEventListener('click', () => this.#showMonth(1));
    this.#days.addEventListener('click', (event) => this.#onDayClick(event));
    this.querySelector('.period-cancel').addEventListener('click', () => this.#popover.hidePopover());
    this.#apply.addEventListener('click', () => {
      const { first, last } = this.#draft;
      this.#select({ first, last });
      this.#popover.hidePopover();
    });

    // Closing without Apply changes nothing, so "Custom" is not chosen either
    this.#popover.addEventListener('toggle', (event) => {
      if (event.newState !== 'closed') return;
      this.#closedAt = Date.now();
      this.#update();
    });
    window.addEventListener('resize', () => this.#position());
    window.addEventListener('scroll', () => this.#position(), { passive: true });

    this.#update();
  }

  setData(period) {
    this.#period = period;
    // The open calendar keeps "Custom" chosen until it closes
    if (!this.#popover.matches(':popover-open')) this.#update();
  }

  #select(period) {
    this.#period = period;
    this.#update();
    Events.emit(EVENTS.periodSelected, { period });
  }

  #update() {
    const chosen = this.#period.preset ?? PeriodPickerComponent.CUSTOM;
    for (const radio of this.querySelectorAll('[name="period"]')) radio.checked = radio.value === chosen;
    this.#customLabel.textContent = this.#period.preset ? 'Custom' : Period.label(this.#period);
  }

  // MARK: Popover
  #open() {
    // A click on "Custom" while the calendar is open has just closed it
    if (Date.now() - this.#closedAt < PeriodPickerComponent.REOPEN_DELAY_MS) return;
    const { first, last } = Period.range(this.#period);
    this.#draft = { first, last, month: PeriodPickerComponent.#firstOfMonth(last) };
    this.#renderDraft();
    this.#popover.showPopover();
    this.#position();
  }

  // Below "Custom", aligned with its right edge
  #position() {
    if (!this.#popover.matches(':popover-open')) return;
    const { WINDOW_MARGIN } = PeriodPickerComponent;
    const button = this.#customLabel.getBoundingClientRect();
    const offset = parseFloat(Dom.cssVar('--menu-offset')) || 0;
    const windowWidth = document.documentElement.clientWidth;
    const highestRight = windowWidth - parseFloat(Dom.cssVar('--period-picker-width')) - WINDOW_MARGIN;
    this.#popover.style.top = `${button.bottom + offset}px`;
    this.#popover.style.right = `${Math.max(WINDOW_MARGIN, Math.min(windowWidth - button.right, highestRight))}px`;
  }

  // MARK: Calendar
  static #firstOfMonth(day) {
    return new Date(day.getFullYear(), day.getMonth(), 1);
  }

  #showMonth(step) {
    const { month } = this.#draft;
    this.#draft.month = new Date(month.getFullYear(), month.getMonth() + step, 1);
    this.#renderDraft();
  }

  // The first click starts a new range, the second one ends it, in any order
  #onDayClick(event) {
    const button = event.target.closest('.period-day');
    if (!button) return;
    const day = Period.fromIso(button.dataset.day);
    const { first, last } = this.#draft;
    if (first === null || last !== null) Object.assign(this.#draft, { first: day, last: null });
    else Object.assign(this.#draft, day < first ? { first: day, last: first } : { last: day });
    this.#renderDraft();
    this.#days.querySelector(`[data-day="${button.dataset.day}"]`).focus();
  }

  #onInput(field, input) {
    const day = input.value ? Period.fromIso(input.value) : null;
    this.#draft[field] = day;
    if (day !== null && this.#isSelectable(day)) this.#draft.month = PeriodPickerComponent.#firstOfMonth(day);
    this.#renderDraft({ keepInputs: true });
  }

  // While a year is being typed, the input reports years like 0002
  #isSelectable(day) {
    return day >= Period.fromIso(EARLIEST_DAY) && day <= Period.today();
  }

  #lengthOfDraft() {
    const { first, last } = this.#draft;
    if (first === null || last === null || first > last || !this.#isSelectable(first) || !this.#isSelectable(last)) return null;
    const days = Period.countDays({ first, last });
    return days <= MAX_PERIOD_DAYS ? days : null;
  }

  // keepInputs: writing to a date input while the user types in it would
  // interrupt them
  #renderDraft({ keepInputs = false } = {}) {
    const { first, last, month } = this.#draft;
    const today = Period.today();

    for (const [field, input] of Object.entries(this.#inputs)) {
      if (!keepInputs) input.value = this.#draft[field] ? Period.toIso(this.#draft[field]) : '';
      input.min = EARLIEST_DAY;
      input.max = Period.toIso(today);
    }

    this.#month.textContent = month.toLocaleDateString('en-GB', { month: 'long', year: 'numeric' });
    this.querySelector('.period-previous').disabled = month <= Period.fromIso(EARLIEST_DAY);
    this.querySelector('.period-next').disabled = +month === +PeriodPickerComponent.#firstOfMonth(today);
    this.#renderDays();

    const days = this.#lengthOfDraft();
    this.#apply.disabled = days === null;
    if (days !== null) this.#length.textContent = Format.count(days, 'day');
    else this.#length.textContent = first !== null && last === null ? 'Choose the end' : 'Invalid period';
  }

  #renderDays() {
    const { first, last, month } = this.#draft;
    const count = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
    const days = Array.from({ length: count }, (_, index) => {
      const day = Period.addDays(month, index);
      const isEnd = +day === +first || +day === +last;
      const isBetween = first !== null && last !== null && day > first && day < last;
      const button = Dom.el('button', {
        className: ['period-day', isEnd && 'is-end', isBetween && 'is-between'].filter(Boolean).join(' '),
        text: index + 1,
        attrs: {
          type: 'button',
          'data-day': Period.toIso(day),
          'aria-pressed': String(isEnd || isBetween),
          'aria-label': day.toLocaleDateString('en-GB', { dateStyle: 'long' }),
        },
      });
      // Weeks start on Monday; getDay() counts from Sunday
      if (index === 0) button.style.gridColumnStart = (day.getDay() + 6) % 7 + 1;
      button.disabled = !this.#isSelectable(day);
      return button;
    });
    const weekdays = PeriodPickerComponent.WEEKDAYS.map((text) => Dom.el('span', { className: 'period-weekday', text }));
    this.#days.replaceChildren(...weekdays, ...days);
  }
}

PeriodPickerComponent.define('mq-period-picker');
