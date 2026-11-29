/* The dialog to confirm actions that cannot be undone.
 *
 * Used for sends and deletions.
 *
 * The dialog **shows the action's details** for the user to review. Do
 * not ask the user to type a confirmation.
 *
 * Do not put the confirm button in the same place as the button that
 * opens the dialog.
 *
 * The caller supplies the details and the button's label.
 */

import { el, icon } from './dom.js';
import { Modal } from './modal.js';

/**
 * A confirmation, and the focus it takes and gives back.
 */
export class ConfirmDialog {
  /** Build the dialog over whatever opened it.
   *
   * @param {Object} what The action to confirm.
   * @param {string} what.title The question, as a heading.
   * @param {string} what.about The run and its window.
   * @param {Array<Node>} what.body What is about to happen, restated.
   * @param {string} what.warning The warning that the action cannot be
   *     undone.
   * @param {string} what.confirmLabel The confirm button's label, which
   *     must describe the action. Do not use "OK".
   * @param {string} what.confirmIcon The glyph beside it.
   * @param {boolean} [what.destructive] Whether the action deletes
   *     data.
   * @param {Object} handlers The button handlers.
   * @param {Function} handlers.onConfirm Confirms the action.
   * @param {Function} handlers.onCancel Cancels the action.
   */
  constructor(
    {
      title,
      about,
      body,
      warning,
      confirmLabel,
      confirmIcon,
      destructive = false
    },
    handlers
  ) {
    this.handlers = handlers;

    this.card = el(
      'div',
      {
        class: 'card elev-lg confirm-card',
        role: 'dialog',
        'aria-modal': 'true',
        'aria-label': title
      },
      el(
        'div',
        {},
        el('h2', { class: 'confirm-title', text: title }),
        el('span', { class: 'muted meta', text: about })
      ),
      ...body,
      el(
        'span',
        { class: 'confirm-warning meta' },
        icon('warning-circle'),
        el('span', { text: warning })
      ),
      el(
        'div',
        { class: 'confirm-actions' },
        el(
          'button',
          {
            type: 'button',
            class: destructive ? 'btn btn-danger' : 'btn btn-primary',
            onclick: () => {
              /* Close the dialog before the action starts, because the
               * action changes the screen. */
              this.dismiss();
              handlers.onConfirm();
            }
          },
          icon(confirmIcon),
          confirmLabel
        ),
        el(
          'button',
          {
            type: 'button',
            class: 'btn btn-secondary',
            onclick: () => this.close()
          },
          'Cancel'
        )
      )
    );

    this.modal = new Modal(this.card, {
      scrimClass: 'scrim scrim-centred',
      onClose: () => handlers.onCancel()
    });

    this.element = this.modal.element;
  }

  /** Open the dialog, and move the focus into it.
   *
   * @param {Node} parent The parent element.
   * @returns {void}
   */
  open(parent) {
    this.modal.open(parent);
  }

  /** Close the dialog, and return the focus to the previous element.
   *
   * This does not cancel the action. Both buttons close the dialog.
   *
   * @returns {void}
   */
  dismiss() {
    this.modal.dismiss();
  }

  /** Close without going ahead.
   *
   * @returns {void}
   */
  close() {
    this.modal.close();
  }
}
