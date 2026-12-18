// <mq-bar-chart id="chart-devices"></mq-bar-chart>
//
// A horizontal bar chart of percentages that fills the card's width. It
// grows with the number of bars, so every label stays readable.
//
// setData(series): see Charts for the series format
class BarChartComponent extends Component {
  static BAR_HEIGHT = 28;     // px per bar
  static AXIS_PADDING = 40;   // px for the x axis and spacing
  static BAR_RADIUS = 4;
  static TICK_FONT_SIZE = { x: 11, y: 12 };

  #canvas;

  render() {
    this.#canvas = Dom.el('canvas');
    this.append(this.#canvas);
  }

  setData({ labels, values, absolutes = [] }) {
    const { BAR_HEIGHT, AXIS_PADDING, BAR_RADIUS, TICK_FONT_SIZE } = BarChartComponent;
    this.style.height = `${labels.length * BAR_HEIGHT + AXIS_PADDING}px`;
    const colors = Charts.themeColors();

    Charts.draw(this.#canvas, {
      type: 'bar',
      data: {
        labels,
        datasets: [{
          data: values,
          backgroundColor: Charts.palette(1)[0],
          borderRadius: BAR_RADIUS,
          borderSkipped: false,
        }],
      },
      options: {
        indexAxis: 'y',
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: { label: Charts.percentTooltip(absolutes) },
          },
        },
        scales: {
          x: {
            max: 100,
            grid: { color: colors.grid },
            ticks: {
              color: colors.text,
              font: { size: TICK_FONT_SIZE.x },
              callback: (v) => `${v}%`,
            },
          },
          y: {
            grid: { display: false },
            ticks: {
              color: colors.text,
              font: { size: TICK_FONT_SIZE.y },
            },
          },
        },
      },
    }, (chart, { text, grid }) => {
      chart.data.datasets[0].backgroundColor = Charts.palette(1)[0];
      chart.options.scales.x.grid.color = grid;
      chart.options.scales.x.ticks.color = text;
      chart.options.scales.y.ticks.color = text;
    });
  }
}

BarChartComponent.define('mq-bar-chart');
