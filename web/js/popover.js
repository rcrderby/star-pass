/* A panel that opens beside a control.
 *
 * Escape, or a click outside, closes the panel.
 *
 * Only one panel can be open at a time.
 */

import { el } from './dom.js';

/* The minimum space between a panel and the edge of the window. */
const EDGE = 8;

/* The open panel. */
let open = null;

/** Return whether a panel is open.
 *
 * Check this before Escape clears the selection, because Escape must
 * close an open panel first.
 *
 * @returns {boolean} Whether the popover is open.
 */
export function anyPopoverOpen() {
  return open !== null;
}

/** Close any open panel.
 *
 * @returns {void}
 */
export function closeAnyPopover() {
  if (open !== null) {
    const closing = open;

    open = null;
    closing.close();
  }
}

/* Use one set of listeners for the page, so that panels do not need to
 * remove them.
 *
 * Use the capture phase, so that a click on another panel's control
 * closes this panel first. */
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') {
    closeAnyPopover();
  }
});

document.addEventListener('pointerdown', (event) => {
  if (open !== null && !open.element.contains(event.target)) {
    closeAnyPopover();
  }
}, true);

/**
 * A control and the panel that it opens.
 */
export class Popover {
  /** Create the control and set the panel's contents.
   *
   * @param {Object} options The modal's options.
   * @param {HTMLElement} options.trigger The button that opens it.
   * @param {Function} options.contents Returns the panel's contents.
   *     Called each time it opens, so that they are current.
   * @param {number} options.width The panel's width, in pixels.
   * @param {number} [options.top] The space below the trigger, in
   *     pixels.
   * @param {boolean} [options.bindClick] Whether a click on the control
   *     opens the panel. Use false for a field that opens on focus,
   *     because the click would close it.
   */
  constructor({ trigger, contents, width, top = 38, bindClick = true }) {
    this.trigger = trigger;
    this.contents = contents;
    this.width = width;
    this.top = top;
    this.panel = null;

    this.element = el('div', { class: 'popover-anchor' }, trigger);
    this.trigger.setAttribute('aria-expanded', 'false');

    if (bindClick) {
      this.trigger.addEventListener('click', () => this.toggle());
    }
  }

  /** Open the popover if it is closed, or close it if it is open.
   *
   * @returns {void}
   */
  toggle() {
    if (this.panel === null) {
      this.show();
    } else {
      closeAnyPopover();
    }
  }

  /** Open the popover, and close any other open one.
   *
   * @returns {void}
   */
  show() {
    closeAnyPopover();

    this.panel = el('div', { class: 'popover' }, this.contents());

    /* The Content-Security-Policy does not allow style attributes, so
     * set the style in JavaScript. */
    this.panel.style.setProperty('width', `${this.width}px`);

    this.element.append(this.panel);
    this.place();
    this.trigger.setAttribute('aria-expanded', 'true');

    /* Move the panel when the page or the table scrolls. Use the
     * capture phase, because scroll events do not bubble. */
    this.follow = () => this.place();
    document.addEventListener('scroll', this.follow, true);
    window.addEventListener('resize', this.follow);

    open = this;
  }

  /** Move the panel to its anchor.
   *
   * Uses the control's position. 'top' is the distance from its top
   * edge.
   *
   * Moves the panel to stay inside the window, and opens it above the
   * control if there is more space there.
   *
   * @returns {void}
   */
  place() {
    if (this.panel === null) {
      return;
    }

    /* Do not use 'getBoundingClientRect' for the panel's size, because
     * its opening animation changes the result. */
    const anchor = this.element.getBoundingClientRect();
    const width = this.panel.offsetWidth;
    const height = this.panel.offsetHeight;
    const below = anchor.top + this.top;
    const above = anchor.top - height - EDGE;
    const room = below + height <= window.innerHeight - EDGE;

    this.panel.style.setProperty(
      'left',
      `${Math.max(
        EDGE,
        Math.min(anchor.left, window.innerWidth - width - EDGE)
      )}px`
    );
    this.panel.style.setProperty(
      'top',
      `${room || above < EDGE ? below : above}px`
    );
  }

  /** Remove the panel.
   *
   * Call 'closeAnyPopover', and not this method, so that the open panel
   * is updated.
   *
   * @returns {void}
   */
  close() {
    if (this.panel !== null) {
      document.removeEventListener('scroll', this.follow, true);
      window.removeEventListener('resize', this.follow);
      this.panel.remove();
      this.panel = null;
      this.trigger.setAttribute('aria-expanded', 'false');
    }
  }
}
