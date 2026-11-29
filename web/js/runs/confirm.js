/* The details of a run to delete.
 *
 * Shows the run's counts for the user to review.
 *
 * **This does not delete shifts in Amplify.** A run that sent shifts
 * cannot be deleted. The text lists what is deleted and what is not.
 */

import { ConfirmDialog } from '../confirm.js';
import { counted, windowText } from '../format.js';
import { el } from '../dom.js';
import { runStatusTag } from './summary.js';

/* Use the same question as the command line. */
const QUESTION = 'Delete this run and everything in it?';

/* Shown last, in the alert color. */
const NO_UNDO = 'This cannot be undone.';

/* The data that is deleted with a run, and the data that remains. */
const WHAT_GOES = (
  'This also deletes the run\'s revisions, events, opportunities, '
  + 'change log, and jobs. Its unmatched titles remain in the '
  + 'unmatched title log.'
);

/* The confirm button's label, which must describe the action. */
const CONFIRM = 'Delete this run';

/** Return the text that describes the run to delete.
 *
 * @param {Object} run The run from the API.
 * @returns {string} The text.
 */
export function restatement(run) {
  const { counts } = run;

  return (
    `${counted(counts.events, 'event')}, `
    + `${counted(counts.shifts, 'shift')}, `
    + `${counted(run.currentRevision, 'revision')}.`
  );
}

/** Return the confirmation for deleting a run.
 *
 * @param {Object} what The action to confirm.
 * @param {Object} what.run The run to delete.
 * @param {Object} handlers The button handlers.
 * @param {Function} handlers.onConfirm Confirms the action.
 * @param {Function} handlers.onCancel Cancels the action.
 * @returns {ConfirmDialog} The dialog.
 */
export function deleteDialog({ run }, handlers) {
  return new ConfirmDialog(
    {
      title: QUESTION,
      about: `${run.calendar} · ${windowText(run.window)}`,
      body: [
        el(
          'div',
          { class: 'delete-holds' },
          el('span', { class: 'confirm-line', text: restatement(run) }),
          runStatusTag(run)
        ),
        el('p', { class: 'muted meta', text: WHAT_GOES })
      ],
      warning: NO_UNDO,
      confirmLabel: CONFIRM,
      confirmIcon: 'trash',
      destructive: true
    },
    handlers
  );
}
