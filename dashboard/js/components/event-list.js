// <mq-event-list id="event-list"></mq-event-list>
//
// The names of all custom events with their counts, most frequent first, and
// a search field. A click emits EVENTS.eventSelected with { name }.
//
// setData({ events: [{ name, count }], selected }): selected is a name or null
class EventListComponent extends Component {
  #search;
  #list;
  #summary;
  #events = [];
  #selected = null;

  render() {
    this.#search = Dom.el('input', {
      className: 'input',
      attrs: { type: 'search', placeholder: 'Search events', 'aria-label': 'Search events', autocomplete: 'off', spellcheck: 'false' },
    });
    this.#list = Dom.el('div', { className: 'event-list-items' });
    this.#summary = Dom.el('p', { className: 'event-list-summary' });
    this.append(this.#search, this.#list, this.#summary);

    this.#search.addEventListener('input', () => this.#renderItems());
    this.#list.addEventListener('click', (event) => {
      const item = event.target.closest('.event-list-item');
      if (!item || item.dataset.name === this.#selected) return;
      this.#selected = item.dataset.name;
      this.#markSelected();
      Events.emit(EVENTS.eventSelected, { name: this.#selected });
    });
  }

  setData({ events, selected }) {
    const focused = this.#list.contains(document.activeElement) ? document.activeElement.dataset.name : null;
    this.#events = events;
    this.#selected = selected;
    this.#renderItems();
    this.#items().find((item) => item.dataset.name === focused)?.focus();

    const total = events.reduce((sum, { count }) => sum + count, 0);
    this.#summary.textContent = `${Format.count(events.length, 'event name')}, ${Format.count(total, 'event')}`;
  }

  #items() {
    return [...this.#list.querySelectorAll('.event-list-item')];
  }

  #renderItems() {
    const query = this.#search.value.trim().toLowerCase();
    const matches = this.#events.filter(({ name }) => name.toLowerCase().includes(query));
    const highest = Math.max(...this.#events.map(({ count }) => count));

    this.#list.replaceChildren(...matches.map(({ name, count }) => {
      const bar = Dom.el('span', { className: 'event-list-bar' });
      bar.style.width = `${count / highest * 100}%`;
      return Dom.el('button', { className: 'event-list-item', attrs: { type: 'button', title: name, 'data-name': name } }, [
        Dom.el('span', { className: 'event-list-name', text: name || EMPTY_EVENT_NAME }),
        Dom.el('span', { className: 'event-list-count', text: Format.number(count) }),
        bar,
      ]);
    }));
    if (matches.length === 0) {
      const text = this.#events.length === 0 ? 'No events' : 'No event matches your search';
      this.#list.append(Dom.el('p', { className: 'event-list-empty', text }));
    }
    this.#markSelected();
  }

  #markSelected() {
    for (const item of this.#items()) item.setAttribute('aria-current', String(item.dataset.name === this.#selected));
  }
}

EventListComponent.define('mq-event-list');
