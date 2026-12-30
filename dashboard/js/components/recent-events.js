// <mq-recent-events id="recent-events"></mq-recent-events>
//
// The latest single events, newest first. Each opens to show all properties
// and where the event came from. "Load more" emits EVENTS.moreRequested.
//
// setData({ events, hasMore }): events as sent by the API, all loaded so far
// setLoadFailed(): the last "Load more" failed
class RecentEventsComponent extends Component {
  #list;
  #empty;
  #moreButton;
  #footer;
  #openIds = new Set(); // stay open when the list is refreshed

  render() {
    this.#list = Dom.el('ul');
    this.#empty = Dom.el('p', { className: 'text-secondary', text: 'No event matches these filters' });
    this.#empty.hidden = true;
    this.#moreButton = Dom.el('button', { className: 'btn', attrs: { type: 'button' } });
    this.#footer = Dom.el('div', { className: 'recent-events-footer' }, [this.#moreButton]);
    this.#footer.hidden = true;
    this.append(this.#list, this.#empty, this.#footer);

    this.#moreButton.addEventListener('click', () => {
      this.#moreButton.disabled = true;
      Events.emit(EVENTS.moreRequested);
    });
  }

  setData({ events, hasMore }) {
    const focusedId = document.activeElement?.closest('.recent-event')?.dataset.id;
    this.#list.replaceChildren(...events.map((event) => this.#item(event)));
    if (focusedId) this.#list.querySelector(`[data-id="${CSS.escape(focusedId)}"] button`)?.focus({ preventScroll: true });
    this.#setMoreButton('Load more');
    this.#empty.hidden = events.length > 0;
    this.#footer.hidden = !hasMore;
  }

  setLoadFailed() {
    this.#setMoreButton('Could not load, try again');
  }

  #setMoreButton(text) {
    this.#moreButton.textContent = text;
    this.#moreButton.disabled = false;
  }

  #item(event) {
    const item = Dom.el('li', { className: 'recent-event', attrs: { 'data-id': event.event_id } });
    const row = Dom.el('button', { className: 'recent-event-row', attrs: { type: 'button' } }, [
      Dom.el('time', { text: Format.dateTime(new Date(event.timestamp)), attrs: { datetime: event.timestamp } }),
      RecentEventsComponent.#summary(event.properties),
      Dom.el('span', { className: 'recent-event-origin', text: [event.device_model, event.app_version].filter(Boolean).join(', ') }),
      Dom.el('span', { className: 'recent-event-chevron' }),
    ]);
    item.append(row);

    let details = null;
    const update = () => {
      const isOpen = this.#openIds.has(event.event_id);
      row.setAttribute('aria-expanded', String(isOpen));
      if (isOpen) {
        details ??= RecentEventsComponent.#details(event);
        item.append(details);
      } else {
        details?.remove();
      }
    };
    row.addEventListener('click', () => {
      if (!this.#openIds.delete(event.event_id)) this.#openIds.add(event.event_id);
      update();
    });
    update();
    return item;
  }

  // 'screen: home   load_ms: 206', cut off by CSS where the row ends
  static #summary(properties) {
    const entries = Object.entries(properties);
    if (entries.length === 0) return Dom.el('span', { className: 'recent-event-summary text-secondary', text: 'No properties' });
    return Dom.el('span', { className: 'recent-event-summary' }, entries.map(([name, value]) => Dom.el('span', {}, [
      Dom.el('span', { className: 'text-secondary', text: `${name}: ` }),
      RecentEventsComponent.#shortValue(value),
    ])));
  }

  static #shortValue(value) {
    if (Array.isArray(value)) return '[…]';
    return value !== null && typeof value === 'object' ? '{…}' : String(value);
  }

  static #details(event) {
    const properties = Object.entries(event.properties);
    return Dom.el('div', { className: 'recent-event-details' }, [
      Dom.el('div', {}, [
        Dom.el('h4', { text: 'Properties' }),
        properties.length > 0
          ? RecentEventsComponent.#definitions(properties)
          : Dom.el('p', { className: 'text-secondary', text: 'Sent without properties' }),
      ]),
      Dom.el('div', {}, [
        Dom.el('h4', { text: 'Context' }),
        RecentEventsComponent.#definitions([
          ['App', event.app_id],
          ['Version', event.app_version ?? PLACEHOLDER],
          ['Device', event.device_model ?? PLACEHOLDER],
          ['OS version', event.os_version ?? PLACEHOLDER],
          ['Session', event.session_id],
          ['Event ID', event.event_id],
        ]),
      ]),
    ]);
  }

  static #definitions(entries) {
    return Dom.el('dl', {}, entries.flatMap(([name, value]) => [
      Dom.el('dt', { text: name }),
      Dom.el('dd', {}, [
        value !== null && typeof value === 'object'
          ? Dom.el('pre', { text: JSON.stringify(value, null, 2) })
          : String(value),
      ]),
    ]));
  }
}

RecentEventsComponent.define('mq-recent-events');
