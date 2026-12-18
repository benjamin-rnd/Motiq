// <mq-stat id="stat-dau" period="7d"></mq-stat>
//
// One big value, usually inside an <mq-card>.
//   period: a key of PERIODS; shows its short form after the value and
//           its full label as a tooltip (optional)
//
// setData(text): the value to show, already formatted (see Format)
class StatComponent extends Component {
  #value;

  render() {
    this.#value = Dom.el('span', { className: 'stat-value', text: PLACEHOLDER });
    this.append(this.#value);

    const period = PERIODS[this.getAttribute('period')];
    if (period) {
      this.classList.add('has-tooltip');
      this.dataset.tooltip = period.label;
      this.append(Dom.el('span', { className: 'stat-period', text: period.short }));
    }
  }

  setData(text) {
    this.#value.textContent = text ?? PLACEHOLDER;
  }
}

StatComponent.define('mq-stat');
