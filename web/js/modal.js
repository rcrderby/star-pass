/* Shows a dialog or drawer, and keeps the focus in it.
 *
 * Move the focus into the panel when it opens, and keep it there when
 * the user presses Tab. Return it to the previous element when the
 * panel closes. Escape closes only the panel.
 *
 * The caller supplies the panel. The backdrop's class sets its
 * position.
 */

/* Selects the elements that can have focus. Use it each time, because
 * the panel can change.
 *
 * **Use `a[href]`, and not `[href]`.** The `<use>` elements in icons
 * also have an `href`, but cannot have focus.
 */
const FOCUSABLE = [
  'button:not(:disabled)',
  'a[href]',
  'input:not(:disabled)',
  'select:not(:disabled)',
  'textarea:not(:disabled)',
  '[tabindex]:not([tabindex="-1"])'
].join(', ');

/**
 * A panel over a scrim, and the focus it takes and gives back.
 */
export class Modal {
  /** Build one over whatever opened it.
   *
   * @param {Node} panel The dialog or drawer, with its own `role` and
   *     label.
   * @param {Object} options How it behaves.
   * @param {string} options.scrimClass The backdrop's class, which sets
   *     the panel's position.
   * @param {Function} options.onClose Called when Escape or a click
   *     outside closes the panel. Not called when the caller closes it.
   */
  constructor(panel, { scrimClass, onClose }) {
    this.panel = panel;
    this.onClose = onClose;

    /* The element to return the focus to. */
    this.opener = document.activeElement;

    this.element = document.createElement('div');
    this.element.className = scrimClass;

    /* Close the panel only if the click started on the backdrop. */
    this.element.onmousedown = (event) => {
      if (event.target === this.element) {
        this.close();
      }
    };

    this.element.append(panel);

    this.onKey = (event) => this.key(event);
    document.addEventListener('keydown', this.onKey);
  }

  /** Open the panel, and move the focus into it.
   *
   * @param {Node} parent The parent element.
   * @returns {void}
   */
  open(parent) {
    parent.append(this.element);

    const first = this.panel.querySelector(FOCUSABLE);

    if (first !== null) {
      first.focus();
    }
  }

  /** Keep the focus in the panel, and close it with Escape.
   *
   * @param {KeyboardEvent} event What was pressed.
   * @returns {void}
   */
  key(event) {
    if (event.key === 'Escape') {
      /* Stop Escape from also clearing the selection on the review
       * screen. */
      event.stopPropagation();
      this.close();

      return;
    }

    if (event.key !== 'Tab') {
      return;
    }

    const inside = [...this.panel.querySelectorAll(FOCUSABLE)];

    if (inside.length === 0) {
      return;
    }

    const first = inside[0];
    const last = inside[inside.length - 1];

    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }

  /** Close the panel, and return the focus to the previous element.
   *
   * @returns {void}
   */
  dismiss() {
    document.removeEventListener('keydown', this.onKey);
    this.element.remove();

    if (this.opener !== null && this.opener.isConnected) {
      this.opener.focus();
    }
  }

  /** Close it the way changing your mind closes it.
   *
   * @returns {void}
   */
  close() {
    this.dismiss();
    this.onClose();
  }
}
