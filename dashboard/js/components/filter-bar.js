// <mq-filter-bar id="filters"></mq-filter-bar>
//
// The active property filters as chips, and how many events match them. A
// click on a chip removes its filter (EVENTS.filterChanged), "Clear all"
// removes all of them (EVENTS.filtersCleared). Hidden without filters.
//
// setData({ filters, matching, total }): filters is a Map of property name to
// filter (see js/core/property-filter.js); matching is null while loading
class FilterBarComponent extends Component {
  render() {
    this.hidden = true;
  }

  setData({ filters, matching, total }) {
    this.hidden = filters.size === 0;
    const hadFocus = this.contains(document.activeElement);

    const chips = [...filters].map(([name, filter]) => {
      const chip = Dom.el('button', { className: 'filter-chip', attrs: { type: 'button', title: 'Remove filter' } }, [
        Dom.el('span', { className: 'text-secondary', text: `${name}:` }),
        Dom.el('span', { text: PropertyFilter.label(filter) }),
        Dom.el('span', { className: 'text-secondary', text: '✕', attrs: { 'aria-hidden': 'true' } }),
      ]);
      chip.addEventListener('click', () => Events.emit(EVENTS.filterChanged, { name, filter: null }));
      return chip;
    });
    const summary = Dom.el('span', {
      className: 'text-secondary',
      text: matching === null ? '' : `${Format.number(matching)} of ${Format.count(total, 'event')} match`,
      attrs: { role: 'status' },
    });

    this.replaceChildren(...chips, summary);
    if (filters.size > 1) {
      const clear = Dom.el('button', { className: 'text-btn', text: 'Clear all', attrs: { type: 'button' } });
      clear.addEventListener('click', () => Events.emit(EVENTS.filtersCleared));
      this.append(clear);
    }
    if (hadFocus) this.querySelector('button')?.focus({ preventScroll: true });
  }
}

FilterBarComponent.define('mq-filter-bar');
