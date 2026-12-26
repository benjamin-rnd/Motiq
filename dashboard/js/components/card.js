// <mq-card label="Device Models">…content…</mq-card>
//
// The basic box. Shows its label above its content, with the content's
// children side by side.
//   label: heading of the card (optional)
//
// setNotice(text): shows a short text in place of the content, e.g. when
// loading failed; null shows the content again
class CardComponent extends Component {
  #body;
  #notice;

  render() {
    this.#body = Dom.el('div', { className: 'card-body' });
    this.#body.append(...this.childNodes);
    this.#notice = Dom.el('p', { className: 'card-notice' });
    this.#notice.hidden = true;

    const label = this.getAttribute('label');
    if (label) this.append(Dom.el('span', { className: 'card-label', text: label }));
    this.#body.append(this.#notice);
    this.append(this.#body);
  }

  setNotice(text) {
    this.classList.toggle('has-notice', text !== null);
    this.#notice.hidden = text === null;
    this.#notice.textContent = text ?? '';
  }
}

CardComponent.define('mq-card');
