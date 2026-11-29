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

/* What deleting the run also deletes, and what it does not. */
const WHAT_GOES = (
  'This also deletes the run\'s revisions, events, opportunities, '
  + 'change log, and jobs. Its unmatched titles persist in the '
  + 'unmatched title log.'
);

/* The confirm button's label, which must describe the action. */
const CONFIRM = 'Delete this run';

/** Return the sentence restating what is about to go.
 *
 * @param {Object} run The run, as the contract lists it.
 * @returns {string} The line.
 */
export function restatement(run) {
  const { counts } = run;

  return (
    `${counted(counts.events, 'event')}, `
    + `${counted(counts.shifts, 'shift')}, `
    + `${counted(run.currentRevision, 'revision')}.`
  );
}

/** Return the confirmation in front of deleting a run.
 *
 * @param {Object} what The action to confirm.
 * @param {Object} what.run The run about to go.
 * @param {Object} handlers The button handlers.
 * @param {Function} handlers.onConfirm Confirms the action.
 * @param {Function} handlers.onCancel Cancels the action.
 * @returns {ConfirmDialog} The dialog, ready to open.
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
