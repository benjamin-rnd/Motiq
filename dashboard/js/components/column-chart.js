// <mq-column-chart id="chart-timeline"></mq-column-chart>
//
// A vertical bar chart of counts, e.g. over time.
//   compact: a low chart without axes (optional)
//   action:  what selecting columns does, e.g. "zoom in"; read out by
//            screen readers (optional, needed only with onSelect)
//
// setData({ labels, counts, titles, selected, onSelect }): the first three are
// parallel arrays. The titles head the tooltips and are optional; without
// them, the labels do.
//   onSelect(first, last): makes the columns selectable, by a click, by
//     dragging across several, or with the arrow keys and Enter (Shift+Enter
//     selects up to that column). Gets the indexes; columns without any event
//     cannot be selected (optional)
//   selected: [first, last] of the selected columns, or null (optional)
class ColumnChartComponent extends Component {
  static MAX_BAR_WIDTH = 24;  // px
  static BAR_SHARE = 0.92;    // of the space for each bar, the rest is the gap
  static BAR_RADIUS = 4;
  static MIN_BAR_HEIGHT = 2;  // px, so a count of 1 stays visible in compact charts
  static MAX_Y_TICKS = 5;
  static TICK_FONT_SIZE = 11;
  static UNSELECTED_ALPHA = 0.35;

  #canvas;
  #chart = null;
  #data = null;
  #focused = null;  // index of the column chosen with the arrow keys
  #anchor = null;   // index of the column where dragging started
  #preview = null;  // [first, last] while dragging

  render() {
    this.#canvas = Dom.el('canvas');
    this.append(this.#canvas);

    this.#canvas.addEventListener('pointerdown', (event) => this.#onPointerDown(event));
    this.#canvas.addEventListener('pointermove', (event) => this.#onPointerMove(event));
    this.#canvas.addEventListener('pointerup', (event) => this.#onPointerUp(event));
    this.#canvas.addEventListener('pointercancel', () => this.#stopDragging());
    this.#canvas.addEventListener('keydown', (event) => this.#onKeydown(event));
    this.#canvas.addEventListener('blur', () => this.#focusColumn(null));
  }

  // Charts are redrawn on theme changes, so a removed one must be forgotten
  disconnectedCallback() {
    if (this.#canvas) Charts.clear(this.#canvas);
    this.#chart = null;
  }

  setData({ labels, counts, titles = labels, selected = null, onSelect = null }) {
    this.#data = { counts, titles, selected, onSelect };
    this.#focused = null;
    this.#updateAccessibility();
    const { MAX_BAR_WIDTH, BAR_SHARE, BAR_RADIUS, MIN_BAR_HEIGHT, MAX_Y_TICKS, TICK_FONT_SIZE } = ColumnChartComponent;
    const compact = this.hasAttribute('compact');
    const colors = Charts.themeColors();
    const font = { size: TICK_FONT_SIZE };

    this.#chart = Charts.draw(this.#canvas, {
      type: 'bar',
      data: {
        labels,
        datasets: [{
          // The minimum height would also apply to 0, but not to null
          data: compact ? counts.map((count) => count || null) : counts,
          minBarLength: compact ? MIN_BAR_HEIGHT : undefined,
          backgroundColor: (context) => this.#barColor(context.dataIndex),
          borderRadius: BAR_RADIUS,
          maxBarThickness: MAX_BAR_WIDTH,
          categoryPercentage: 1,
          barPercentage: BAR_SHARE,
        }],
      },
      options: {
        maintainAspectRatio: false,
        // The whole column reacts, not only its bar, which may be tiny
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: {
            displayColors: false,
            callbacks: {
              title: (items) => titles[items[0].dataIndex],
              label: (item) => Format.count(counts[item.dataIndex], 'event'),
            },
          },
        },
        scales: {
          x: {
            display: !compact,
            grid: { display: false },
            ticks: { color: colors.text, font, maxRotation: 0, autoSkipPadding: 24 },
          },
          y: {
            display: !compact,
            border: { display: false },
            grid: { color: colors.grid },
            ticks: { color: colors.text, font, precision: 0, maxTicksLimit: MAX_Y_TICKS, callback: (value) => Format.number(value) },
          },
        },
      },
      plugins: [{ id: 'selection', beforeDatasetsDraw: (chart) => this.#drawSelection(chart) }],
    }, (chart, { text, grid }) => {
      chart.options.scales.x.ticks.color = text;
      chart.options.scales.y.ticks.color = text;
      chart.options.scales.y.grid.color = grid;
    });
  }

  // MARK: Appearance
  // The columns to show as selected
  #shownSelection() {
    return this.#preview ?? this.#data.selected;
  }

  #barColor(index) {
    const color = Charts.palette(1)[0];
    const selection = this.#shownSelection();
    if (selection === null || (index >= selection[0] && index <= selection[1])) return color;
    return Chart.helpers.color(color).alpha(ColumnChartComponent.UNSELECTED_ALPHA).rgbString();
  }

  // A band behind the selected columns, so that tiny bars stand out too
  #drawSelection({ ctx, chartArea, scales }) {
    const selection = this.#shownSelection();
    if (selection === null) return;
    const halfColumn = chartArea.width / this.#data.counts.length / 2;
    const left = scales.x.getPixelForValue(selection[0]) - halfColumn;
    const right = scales.x.getPixelForValue(selection[1]) + halfColumn;
    ctx.save();
    ctx.fillStyle = Dom.cssVar('--active-bg');
    ctx.fillRect(left, chartArea.top, right - left, chartArea.height);
    ctx.restore();
  }

  // MARK: Selection
  #select(from, to) {
    const [first, last] = from <= to ? [from, to] : [to, from];
    if (this.#data.counts.slice(first, last + 1).some((count) => count > 0)) this.#data.onSelect(first, last);
  }

  #indexAt(event) {
    const x = event.clientX - this.#canvas.getBoundingClientRect().left;
    const index = this.#chart.scales.x.getValueForPixel(x);
    return Math.min(Math.max(index, 0), this.#data.counts.length - 1);
  }

  #onPointerDown(event) {
    if (event.button !== 0 || !this.#data?.onSelect) return;
    this.#canvas.setPointerCapture(event.pointerId);
    this.#anchor = this.#indexAt(event);
    this.#showPreview(this.#anchor);
  }

  #onPointerMove(event) {
    if (this.#anchor !== null) this.#showPreview(this.#indexAt(event));
  }

  #onPointerUp(event) {
    if (this.#anchor === null) return;
    const from = this.#anchor;
    const to = this.#indexAt(event);
    this.#stopDragging();
    this.#select(from, to);
  }

  #showPreview(index) {
    this.#preview = [Math.min(this.#anchor, index), Math.max(this.#anchor, index)];
    this.#chart.update('none');
  }

  #stopDragging() {
    this.#anchor = null;
    this.#preview = null;
    this.#chart?.update('none');
  }

  // MARK: Keyboard
  // The canvas acts as a slider: its value is the column in focus
  #updateAccessibility() {
    const { counts, onSelect } = this.#data;
    this.classList.toggle('is-selectable', onSelect !== null);
    if (onSelect === null) {
      for (const name of ['tabindex', 'role', 'aria-label', 'aria-valuemin', 'aria-valuemax', 'aria-valuenow', 'aria-valuetext']) {
        this.#canvas.removeAttribute(name);
      }
      return;
    }
    const attrs = {
      tabindex: 0,
      role: 'slider',
      'aria-label': `Columns. Press Enter to ${this.getAttribute('action')}`,
      'aria-valuemin': 1,
      'aria-valuemax': counts.length,
    };
    for (const [name, value] of Object.entries(attrs)) this.#canvas.setAttribute(name, value);
    this.#describeColumn(this.#data.selected?.[0] ?? 0);
  }

  #describeColumn(index) {
    this.#canvas.setAttribute('aria-valuenow', index + 1);
    this.#canvas.setAttribute('aria-valuetext', `${this.#data.titles[index]}: ${Format.count(this.#data.counts[index], 'event')}`);
  }

  #focusColumn(index) {
    this.#focused = index;
    if (!this.#chart) return;
    const active = index === null ? [] : [{ datasetIndex: 0, index }];
    this.#chart.setActiveElements(active);
    this.#chart.tooltip.setActiveElements(active, { x: 0, y: 0 });
    this.#chart.update('none');
    if (index !== null) this.#describeColumn(index);
  }

  #onKeydown(event) {
    if (!this.#data?.onSelect) return;
    const { counts, selected } = this.#data;
    const last = counts.length - 1;
    const current = this.#focused ?? selected?.[0] ?? 0;
    const targets = {
      ArrowRight: this.#focused === null ? current : Math.min(current + 1, last),
      ArrowLeft:  this.#focused === null ? current : Math.max(current - 1, 0),
      Home:       0,
      End:        last,
    };
    if (event.key in targets) {
      event.preventDefault();
      this.#focusColumn(targets[event.key]);
    } else if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      this.#select(event.shiftKey && selected ? selected[0] : current, current);
    }
  }
}

ColumnChartComponent.define('mq-column-chart');
