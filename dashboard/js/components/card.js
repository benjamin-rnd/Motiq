// <mq-card label="Device Models">…content…</mq-card>
//
// The basic box. Shows its label above its content, with the content's
// children side by side.
//   label: heading of the card (optional)
class CardComponent extends Component {
  render() {
    const body = Dom.el('div', { className: 'card-body' });
    body.append(...this.childNodes);

    const label = this.getAttribute('label');
    if (label) this.append(Dom.el('span', { className: 'card-label', text: label }));
    this.append(body);
  }
}

CardComponent.define('mq-card');
