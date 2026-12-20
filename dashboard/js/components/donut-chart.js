// <mq-donut-chart id="chart-os" legend="scroll" period="7d"></mq-donut-chart>
//
// A donut chart with its legend below, usually inside an <mq-card>.
//   legend: "scroll" for legends that may hold many entries: they flow
//           into two columns and scroll if needed (optional)
//   period: a key of PERIODS; shows its label as a caption (optional)
//   empty:  text shown instead of donut and legend while there is no data
//           (optional, default CHART_EMPTY_LABEL)
//
// setData(series): see Charts for the series format
class DonutChartComponent extends Component {
  static CUTOUT = '68%';
  static HOVER_OFFSET = 4;
  static SPACING = 1;         // px gap between segments
  static SEGMENT_RADIUS = 4;  // px, like the bar chart's BAR_RADIUS

  #canvas;
  #legend;
  #empty;
  #updateLegendOverflow = null; // set for scrolling legends only

  render() {
    this.#canvas = Dom.el('canvas');
    this.#legend = Dom.el('div', { className: 'donut-legend' });
    this.#empty = Charts.emptyState();
    this.append(this.#canvas, this.#empty, this.#legend);

    if (this.getAttribute('legend') === 'scroll') {
      this.#legend.classList.add('donut-legend--scroll');
      this.#watchLegendOverflow();
    }

    const period = PERIODS[this.getAttribute('period')];
    if (period) this.append(Dom.el('span', { className: 'donut-caption', text: period.label }));
  }

  setData(series) {
    const isEmpty = Charts.isEmpty(series);
    this.#canvas.hidden = isEmpty;
    this.#legend.hidden = isEmpty;
    this.#empty.hidden = !isEmpty;
    if (isEmpty) {
      Charts.showEmpty(this.#empty, this, series);
      Charts.clear(this.#canvas);
      return;
    }

    const { labels, values, absolutes = [] } = series;
    this.#renderLegend(labels, values, absolutes);
    this.#updateLegendOverflow?.();

    // Draw at the displayed size. Letting Chart.js size the canvas while CSS
    // forces it smaller breaks hit detection, so hover tooltips never show.
    const size = parseFloat(Dom.cssVar('--donut-size'));
    this.#canvas.width = size;
    this.#canvas.height = size;

    // A single visible segment is a closed ring: a gap or rounded ends
    // would only cut it open at the top
    const isRing = values.filter((value) => value > 0).length <= 1;

    Charts.draw(this.#canvas, {
      type: 'doughnut',
      data: {
        labels,
        datasets: [{
          data: values,
          backgroundColor: Charts.palette(labels.length),
          borderWidth: 0,
          borderRadius: isRing ? 0 : DonutChartComponent.SEGMENT_RADIUS,
          hoverOffset: DonutChartComponent.HOVER_OFFSET,
        }],
      },
      options: {
        responsive: false,
        cutout: DonutChartComponent.CUTOUT,
        spacing: isRing ? 0 : DonutChartComponent.SPACING,
        plugins: {
          legend: { display: false },
          // Same content as the bar chart tooltips: name, then share and count
          tooltip: {
            callbacks: {
              title: (items) => items[0].label,
              label: Charts.percentTooltip(absolutes),
            },
          },
        },
      },
    }, (chart) => {
      chart.data.datasets[0].backgroundColor = Charts.palette(chart.data.labels.length);
    });
  }

  #renderLegend(labels, values, absolutes) {
    const colors = Charts.paletteCssVars(labels.length);
    this.#legend.replaceChildren(...labels.map((label, i) => {
      const dot = Dom.el('span', { className: 'donut-legend-dot' });
      dot.style.background = colors[i];
      const absolute = absolutes[i] != null ? ` (${absolutes[i]})` : '';
      return Dom.el('div', { className: 'donut-legend-item' }, [dot, `${label}: ${values[i]}%${absolute}`]);
    }));
  }

  // Marks a scrolling legend with .has-more while entries are hidden below,
  // which fades out its bottom edge as a hint to scroll
  #watchLegendOverflow() {
    const legend = this.#legend;
    this.#updateLegendOverflow = () => {
      const hiddenBelow = legend.scrollHeight - legend.scrollTop - legend.clientHeight;
      legend.classList.toggle('has-more', hiddenBelow > 1);
    };
    legend.addEventListener('scroll', this.#updateLegendOverflow, { passive: true });
    new ResizeObserver(this.#updateLegendOverflow).observe(legend);
  }
}

DonutChartComponent.define('mq-donut-chart');
