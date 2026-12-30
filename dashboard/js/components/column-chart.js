// <mq-column-chart id="chart-timeline"></mq-column-chart>
//
// A vertical bar chart of counts, e.g. over time.
//   compact: a low chart without axes (optional)
//
// setData({ labels, counts, titles }): three parallel arrays. The titles head
// the tooltips and are optional; without them, the labels do.
class ColumnChartComponent extends Component {
  static MAX_BAR_WIDTH = 24;  // px
  static BAR_SHARE = 0.92;    // of the space for each bar, the rest is the gap
  static BAR_RADIUS = 4;
  static MIN_BAR_HEIGHT = 2;  // px, so a count of 1 stays visible in compact charts
  static MAX_Y_TICKS = 5;
  static TICK_FONT_SIZE = 11;

  #canvas;

  render() {
    this.#canvas = Dom.el('canvas');
    this.append(this.#canvas);
  }

  // Charts are redrawn on theme changes, so a removed one must be forgotten
  disconnectedCallback() {
    if (this.#canvas) Charts.clear(this.#canvas);
  }

  setData({ labels, counts, titles = labels }) {
    const { MAX_BAR_WIDTH, BAR_SHARE, BAR_RADIUS, MIN_BAR_HEIGHT, MAX_Y_TICKS, TICK_FONT_SIZE } = ColumnChartComponent;
    const compact = this.hasAttribute('compact');
    const colors = Charts.themeColors();
    const font = { size: TICK_FONT_SIZE };

    Charts.draw(this.#canvas, {
      type: 'bar',
      data: {
        labels,
        datasets: [{
          // The minimum height would also apply to 0, but not to null
          data: compact ? counts.map((count) => count || null) : counts,
          minBarLength: compact ? MIN_BAR_HEIGHT : undefined,
          backgroundColor: Charts.palette(1)[0],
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
    }, (chart, { text, grid }) => {
      chart.data.datasets[0].backgroundColor = Charts.palette(1)[0];
      chart.options.scales.x.ticks.color = text;
      chart.options.scales.y.ticks.color = text;
      chart.options.scales.y.grid.color = grid;
    });
  }
}

ColumnChartComponent.define('mq-column-chart');
