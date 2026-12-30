// <mq-property></mq-property>
//
// One property of an event, inside an <mq-card>: its name, its kind, how many
// events have it, and its values. The API decides how the values are shown
// (`display`), because apps can send anything:
//   values:       the most common values as bars
//   distribution: minimum, average and maximum with a chart
//   unique:       only the number of values and some examples, e.g. for ids
//   nested:       a hint to look at single events
//
// A click on a value or on columns of the chart filters the events by it and
// emits EVENTS.filterChanged with { name, filter }. A second click removes it.
//
// setData({ property, filter }): an entry of `properties` in the API's event
// details, and the filter for it or null (see js/core/property-filter.js)
class PropertyComponent extends Component {
  #name;
  #kind;
  #coverage;
  #content;
  #chart = null;
  #property = null;
  #filter = null;
  #isExpanded = false;

  render() {
    this.#name = Dom.el('h3', { className: 'property-name' });
    this.#kind = Dom.el('span', { className: 'property-kind' });
    this.#coverage = Dom.el('span', { className: 'property-coverage' });
    this.#content = Dom.el('div', { className: 'property-content' });
    this.append(
      Dom.el('div', { className: 'property-header' }, [this.#name, this.#kind, this.#coverage]),
      this.#content,
    );
  }

  setData({ property, filter }) {
    this.#property = property;
    this.#filter = filter;
    this.#name.textContent = property.name;
    this.#kind.textContent = PROPERTY_KIND_LABELS[property.kind];
    this.#coverage.textContent = property.base_count > 0
      ? `in ${Format.share(property.event_count, property.base_count)} of events`
      : '';

    if (property.display === 'distribution') {
      this.#renderDistribution(property.numbers);
      return;
    }
    this.#chart = null;
    if (property.display !== 'nested' && property.values.length === 0) {
      this.#content.replaceChildren(PropertyComponent.#hint('Not part of the matching events'));
    } else if (property.display === 'nested') {
      this.#content.replaceChildren(PropertyComponent.#hint('Nested data is not summarized. Open one of the recent events to see it.'));
    } else if (property.display === 'unique') {
      this.#renderUnique(property);
    } else {
      this.#renderValues();
    }
  }

  #emitFilter(filter) {
    Events.emit(EVENTS.filterChanged, { name: this.#property.name, filter });
  }

  static #hint(text) {
    return Dom.el('p', { className: 'property-hint', text });
  }

  static #figures(figures) {
    return Dom.el('dl', { className: 'property-figures' }, figures.map(([label, value]) => Dom.el('div', {}, [
      Dom.el('dt', { text: label }),
      Dom.el('dd', { text: value }),
    ])));
  }

  // MARK: Values
  #renderValues() {
    const { kind, kinds, values } = this.#property;
    const focusedKey = this.#content.contains(document.activeElement) ? document.activeElement.dataset.key : undefined;
    // Filtered values stay in view even if they are rare
    const shown = this.#isExpanded
      ? values
      : values.filter(({ value }, index) => index < PROPERTY_VALUES_SHOWN || PropertyFilter.hasValue(this.#filter, value));

    const list = Dom.el('ul', { className: 'property-values' }, shown.map((entry) => this.#valueItem(entry)));
    list.classList.toggle('is-filtered', Boolean(this.#filter?.values));

    const children = [list];
    if (kind === 'mixed') {
      const sentAs = kinds.filter((name) => name !== 'null').map((name) => PROPERTY_KIND_LABELS[name].toLowerCase());
      children.unshift(PropertyComponent.#hint(`Sent as ${sentAs.join(' and ')}. Check the track calls in your app.`));
    }
    if (values.length > PROPERTY_VALUES_SHOWN && (this.#isExpanded || shown.length < values.length)) {
      children.push(this.#moreButton(values.length - shown.length));
    }
    this.#content.replaceChildren(...children);

    if (focusedKey !== undefined) {
      [...list.querySelectorAll('button')].find((button) => button.dataset.key === focusedKey)?.focus({ preventScroll: true });
    }
  }

  #valueItem({ value, count }) {
    const { kind, event_count: eventCount } = this.#property;
    const text = Format.propertyValue(value, { quoted: kind === 'mixed' });
    const bar = Dom.el('span', { className: 'property-value-bar' });
    bar.style.width = eventCount > 0 ? `${count / eventCount * 100}%` : '0';

    const button = Dom.el('button', {
      className: 'property-value',
      attrs: {
        type: 'button',
        title: `${text}: ${Format.count(count, 'event')}`,
        'aria-pressed': String(PropertyFilter.hasValue(this.#filter, value)),
        'data-key': PropertyFilter.key(value),
      },
    }, [
      Dom.el('span', { className: 'property-value-name', text }),
      Dom.el('span', {}, [bar]),
      Dom.el('span', { className: 'property-value-share', text: Format.share(count, eventCount) }),
    ]);
    button.addEventListener('click', () => this.#emitFilter(PropertyFilter.toggleValue(this.#filter, value)));
    return Dom.el('li', {}, [button]);
  }

  // The API sends only the most common values if there are very many
  #moreButton(hiddenCount) {
    const { values, distinct_count: distinctCount } = this.#property;
    const isComplete = values.length >= distinctCount;
    const more = isComplete ? `Show ${hiddenCount} more` : `Show top ${values.length} of ${Format.number(distinctCount)}`;
    const button = Dom.el('button', {
      className: 'text-btn',
      text: this.#isExpanded ? 'Show fewer' : more,
      attrs: { type: 'button', 'aria-expanded': String(this.#isExpanded) },
    });
    button.addEventListener('click', () => {
      this.#isExpanded = !this.#isExpanded;
      this.#renderValues();
      this.#content.querySelector('.text-btn')?.focus();
    });
    return button;
  }

  #renderUnique({ values, distinct_count: distinctCount }) {
    this.#content.replaceChildren(
      PropertyComponent.#figures([['Different values', Format.number(distinctCount)]]),
      PropertyComponent.#hint(`Most values are unique, e.g. ${values.map(({ value }) => Format.propertyValue(value)).join(', ')}`),
    );
  }

  // MARK: Distribution
  #renderDistribution({ min, average, max, bins }) {
    const last = bins.at(-1);
    // Kept while the property is shown, so a refresh does not animate it again
    const isNew = this.#chart === null;
    this.#chart ??= Dom.el('mq-column-chart', { attrs: { compact: '', action: 'filter' } });

    const figures = PropertyComponent.#figures([
      ['Minimum', Format.measure(min)], ['Average', Format.measure(average)], ['Maximum', Format.measure(max)],
    ]);
    const axis = Dom.el('div', { className: 'property-axis' }, [
      Dom.el('span', { text: Format.measure(bins[0].min) }),
      Dom.el('span', { text: last.max === null ? `${Format.measure(last.min)}+` : Format.measure(last.max) }),
    ]);
    if (isNew) {
      this.#content.replaceChildren(figures, this.#chart, axis);
    } else {
      this.#content.firstElementChild.replaceWith(figures);
      this.#content.lastElementChild.replaceWith(axis);
    }

    const selected = PropertyFilter.coveredBins(this.#filter, bins);
    this.#chart.setData({
      labels: bins.map(Format.range),
      counts: bins.map(({ count }) => count),
      selected,
      onSelect: (from, to) => {
        const isSame = selected !== null && selected[0] === from && selected[1] === to;
        this.#emitFilter(isSame ? null : PropertyFilter.fromBins(bins, from, to));
      },
    });
  }
}

PropertyComponent.define('mq-property');
