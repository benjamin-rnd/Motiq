// <mq-context-list id="context-devices"></mq-context-list>
//
// Where events came from, e.g. the devices, most common first. While filters
// are active, each share is compared with the share among all events, which
// shows what the matching events have in common.
//
// setData({ entries, matching, total, isFiltered }): entries as sent by the
// API ({ value, count, total }); matching and total are the numbers of events
class ContextListComponent extends Component {
  #data = null;
  #isExpanded = false;

  setData(data) {
    this.#data = data;
    this.#update();
  }

  #update() {
    const { entries, matching, total, isFiltered } = this.#data;
    const matches = entries.filter(({ count }) => count > 0);
    const shown = this.#isExpanded ? matches : matches.slice(0, CONTEXT_VALUES_SHOWN);

    this.replaceChildren(Dom.el('ul', { className: 'context-values' }, shown.map((entry) => {
      const name = entry.value ?? 'Unknown';
      const bar = Dom.el('span', { className: 'context-bar' });
      bar.style.width = `${entry.count / matching * 100}%`;
      const share = Dom.el('span', { className: 'context-share', text: Format.share(entry.count, matching) });
      if (isFiltered) share.append(Dom.el('span', { className: 'text-secondary', text: ` vs. ${Format.share(entry.total, total)}` }));
      return Dom.el('li', { className: 'context-value', attrs: { title: `${name}: ${Format.count(entry.count, 'event')}` } }, [
        Dom.el('span', { className: 'context-name', text: name }),
        share,
        bar,
      ]);
    })));

    if (matches.length > CONTEXT_VALUES_SHOWN) this.append(this.#moreButton(matches.length - CONTEXT_VALUES_SHOWN));
  }

  #moreButton(hiddenCount) {
    const button = Dom.el('button', {
      className: 'text-btn',
      text: this.#isExpanded ? 'Show fewer' : `Show ${hiddenCount} more`,
      attrs: { type: 'button', 'aria-expanded': String(this.#isExpanded) },
    });
    button.addEventListener('click', () => {
      this.#isExpanded = !this.#isExpanded;
      this.#update();
      this.querySelector('.text-btn').focus();
    });
    return button;
  }
}

ContextListComponent.define('mq-context-list');
