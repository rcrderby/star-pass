/* The details of a send to confirm.
 *
 * Shows the number of shifts, the run, its window, and each
 * opportunity's new shifts.
 *
 * All of the numbers are from the preview. The request includes the
 * number of shifts as `expectedShiftCount`. The service refuses the
 * send if its count is different.
 */

import { ConfirmDialog } from '../confirm.js';
import { counted, windowText } from '../format.js';
import { el } from '../dom.js';

/* The warning, shown last in the alert color. Show it only in this
 * dialog.
 *
 * Describes what the send creates, and where to undo it. */
const NO_UNDO = (
  'This creates volunteer shifts in Amplify, and cannot be undone in '
  + 'star-pass. To change or remove the shifts later, use the Amplify '
  + 'administrative portal.'
);

/* Explains that the service checks the number again. */
const CHECKED_AGAIN = (
  'star-pass checks Amplify for duplicate shifts again before it sends.'
);

/** Return the sentence restating what is about to happen.
 *
 * @param {Object} preview A preview from the API.
 * @returns {string} The line.
 */
export function restatement(preview) {
  const { totals } = preview;
  const receiving = preview.rows.filter((row) => row.willCreate > 0);
  const parts = [
    `${counted(totals.willCreate, 'shift')} across `
    + `${counted(receiving.length, 'opportunity', 'opportunities')}.`
  ];

  if (totals.alreadyInAmplify) {
    const shifts = counted(totals.alreadyInAmplify, 'shift');
    const verb = totals.alreadyInAmplify === 1 ? 'is' : 'are';

    parts.push(`${shifts} already in Amplify ${verb} not included.`);
  }

  parts.push(CHECKED_AGAIN);

  return parts.join(' ');
}

/** Return the confirmation in front of a send.
 *
 * @param {Object} what The action to confirm.
 * @param {Object} what.run The run, which names the window.
 * @param {Object} what.preview The preview of the send.
 * @param {Object} handlers The button handlers.
 * @param {Function} handlers.onConfirm Confirms the action.
 * @param {Function} handlers.onCancel Cancels the action.
 * @returns {ConfirmDialog} The dialog, ready to open.
 */
export function sendDialog({ run, preview }, handlers) {
  const willCreate = preview.totals.willCreate;

  return new ConfirmDialog(
    {
      title: `Create ${counted(willCreate, 'shift')} in Amplify?`,
      about: `${run.calendar} · ${windowText(run.window)}`,
      body: [
        el('p', { class: 'confirm-line', text: restatement(preview) }),
        el(
          'div',
          { class: 'confirm-rows' },
          preview.rows
            .filter((row) => row.willCreate > 0)
            .map((row) => el(
              'span',
              { class: 'confirm-row' },
              el('span', {
                class: 'confirm-row-name',
                text: row.title === null ? row.needId : row.title
              }),
              el('span', { class: 'mono', text: String(row.willCreate) })
            ))
        )
      ],
      warning: NO_UNDO,
      confirmLabel: `Create ${counted(willCreate, 'shift')}`,
      confirmIcon: 'paper-plane-tilt'
    },
    handlers
  );
}
