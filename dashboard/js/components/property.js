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
// setData(property): an entry of `properties` in the API's event details
class PropertyComponent extends Component {
  #name;
  #kind;
  #coverage;
  #content;
  #chart = null;
  #property = null;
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

  setData(property) {
    this.#property = property;
    this.#name.textContent = property.name;
    this.#kind.textContent = PROPERTY_KIND_LABELS[property.kind];
    this.#coverage.textContent = `in ${Format.share(property.event_count, property.base_count)} of events`;

    if (property.display === 'distribution') {
      this.#renderDistribution(property.numbers);
      return;
    }
    this.#chart = null;
    if (property.display === 'nested') {
      this.#content.replaceChildren(PropertyComponent.#hint('Nested data is not summarized. Open one of the recent events to see it.'));
    } else if (property.display === 'unique') {
      this.#renderUnique(property);
    } else {
      this.#renderValues();
    }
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

  // A value as sent. Texts in mixed properties are quoted, to tell "1" from 1.
  static #valueText(value, isMixed) {
    if (value === null) return 'Empty';
    if (value === '') return '(empty text)';
    if (typeof value === 'boolean') return value ? 'Yes' : 'No';
    return isMixed && typeof value === 'string' ? `"${value}"` : String(value);
  }

  static #binLabel({ min, max }) {
    return max === null ? `${Format.measure(min)} or more` : `${Format.measure(min)} to ${Format.measure(max)}`;
  }

  // MARK: Values
  #renderValues() {
    const { kind, kinds, values, event_count: eventCount } = this.#property;
    const isMixed = kind === 'mixed';
    const shown = this.#isExpanded ? values : values.slice(0, PROPERTY_VALUES_SHOWN);

    const list = Dom.el('ul', { className: 'property-values' }, shown.map(({ value, count }) => {
      const text = PropertyComponent.#valueText(value, isMixed);
      const bar = Dom.el('span', { className: 'property-value-bar' });
      bar.style.width = `${count / eventCount * 100}%`;
      return Dom.el('li', { className: 'property-value', attrs: { title: `${text}: ${Format.count(count, 'event')}` } }, [
        Dom.el('span', { className: 'property-value-name', text }),
        Dom.el('span', {}, [bar]),
        Dom.el('span', { className: 'property-value-share', text: Format.share(count, eventCount) }),
      ]);
    }));

    const children = [list];
    if (isMixed) {
      const sentAs = kinds.filter((name) => name !== 'null').map((name) => PROPERTY_KIND_LABELS[name].toLowerCase());
      children.unshift(PropertyComponent.#hint(`Sent as ${sentAs.join(' and ')}. Check the track calls in your app.`));
    }
    if (values.length > PROPERTY_VALUES_SHOWN) children.push(this.#moreButton());
    this.#content.replaceChildren(...children);
  }

  // The API sends only the most common values if there are very many
  #moreButton() {
    const { values, distinct_count: distinctCount } = this.#property;
    const isComplete = values.length >= distinctCount;
    const more = isComplete
      ? `Show ${values.length - PROPERTY_VALUES_SHOWN} more`
      : `Show top ${values.length} of ${Format.number(distinctCount)}`;
    const button = Dom.el('button', {
      className: 'text-btn',
      text: this.#isExpanded ? 'Show fewer' : more,
      attrs: { type: 'button', 'aria-expanded': String(this.#isExpanded) },
    });
    button.addEventListener('click', () => {
      this.#isExpanded = !this.#isExpanded;
      this.#renderValues();
      this.#content.querySelector('.text-btn').focus();
    });
    return button;
  }

  #renderUnique({ values, distinct_count: distinctCount }) {
    this.#content.replaceChildren(
      PropertyComponent.#figures([['Different values', Format.number(distinctCount)]]),
      PropertyComponent.#hint(`Most values are unique, e.g. ${values.map(({ value }) => PropertyComponent.#valueText(value)).join(', ')}`),
    );
  }

  // MARK: Distribution
  #renderDistribution({ min, average, max, bins }) {
    const last = bins.at(-1);
    // Kept while the property is shown, so a refresh does not animate it again
    const isNew = this.#chart === null;
    this.#chart ??= Dom.el('mq-column-chart', { attrs: { compact: '' } });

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
    this.#chart.setData({ labels: bins.map(PropertyComponent.#binLabel), counts: bins.map(({ count }) => count) });
  }
}

PropertyComponent.define('mq-property');
