// Base class of the dashboard's components: custom elements named mq-*.
//
// Components use the light DOM (no shadow DOM), so the global stylesheets
// style their markup. Each component builds its markup once, in render(),
// when it first enters the page; moving it later does not render it again.
// Components that show data take it through setData(data).
//
// To add a component: subclass Component, implement render() (and setData()
// if it shows data), call YourComponent.define('mq-your-name'), add its
// script to the pages and its styles to css/components/.
class Component extends HTMLElement {
  #rendered = false;

  connectedCallback() {
    if (this.#rendered) return;
    this.#rendered = true;
    this.render();
  }

  render() {}

  static define(tag) {
    if (!customElements.get(tag)) customElements.define(tag, this);
  }
}
