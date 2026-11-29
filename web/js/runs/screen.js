/* The runs list, which is where the page opens.
 *
 * Shows all runs, newest first, with buttons to open or delete each
 * one.
 *
 * **Each run is a link**, so that it can open in a new tab or be
 * bookmarked.
 *
 * **Use `mayDelete` to show the delete button.** Do not use other
 * values to decide this.
 *
 * Always show the service's reason for a refusal.
 */

import { counted } from '../format.js';
import { deleteRun, listRuns } from '../api.js';
import { deleteDialog } from './confirm.js';
import { el, fill, icon, plainClick } from '../dom.js';
import { runIdCallout } from '../runid.js';
import { emptyState } from '../screens.js';
import { refusalNotice } from '../refusal.js';
import { collectedAt, runLabel, runStatusTag } from './summary.js';

/* The heading, and what the list is. */
const TITLE = 'Runs';
const LEDE = (
  'A run is a collection of events, from a single calendar, over a '
  + 'specific range of league dates. Open a run to review its events '
  + 'before sending them to Amplify as volunteer shifts.'
);

/* The label of the button above the list. */
const COLLECT = 'Start a new run';

/* The message when the address has a run that does not exist. Do not
 * open a different run. */
const NO_SUCH_RUN = 'There is no run with that identifier. It may have been deleted.';

/* The message above the service's reason when a deletion is refused. */
const NOT_DELETED = 'That run was not deleted.';

/* The delete button's screen reader label, which includes the run. */
const DELETE_LABEL = 'Delete';

/** Return the line under a run's name.
 *
 * Includes the counts, because runs can have the same calendar and
 * dates.
 *
 * @param {Object} run A run from the API.
 * @returns {string} The text.
 */
function metaText(run) {
  const { counts } = run;
  const parts = [
    `Collected ${collectedAt(run)}`,
    counted(counts.events, 'event'),
    counted(counts.shifts, 'shift')
  ];

  if (counts.uncollected > 0) {
    parts.push(`${counts.uncollected} not collected`);
  }

  return parts.join(' · ');
}

/**
 * The list, and what it is in the middle of doing.
 */
export class RunsScreen {
  /** Save the runs and show them.
   *
   * @param {Object} answers Data from the API.
   * @param {Array<Object>} answers.runs All runs, newest first.
   * @param {boolean} [answers.missing] Whether the address has a run
   *     that does not exist.
   * @param {Object} handlers What the screen's exits do.
   * @param {Function} handlers.onOpenRun Open one, by its path.
   * @param {Function} handlers.onCollectNew Open the collect drawer.
   * @param {Function} handlers.onChanged Reads the runs again after a
   *     deletion.
   * @param {Function} handlers.pathForRun Returns a run's address, for
   *     its link.
   */
  constructor({ runs, missing = false }, handlers) {
    this.state = {
      runs,
      missing,
      busy: false,
      refusal: null
    };

    this.handlers = handlers;
    this.element = el('div', { class: 'runs' });

    this.draw();
  }

  /** Draw the whole screen.
   *
   * @returns {void}
   */
  draw() {
    const { runs, missing, refusal } = this.state;

    /* The message for an empty list already describes a run, so do not
     * show the description above the list. */
    const empty = runs.length === 0;

    fill(
      this.element,
      el(
        'div',
        { class: 'runs-head' },
        el(
          'div',
          {},
          el('h1', { class: 'runs-title', text: TITLE }),
          empty
            ? null
            : el('p', { class: 'muted meta runs-lede', text: LEDE })
        ),
        empty
          ? null
          : el(
            'button',
            {
              type: 'button',
              class: 'btn btn-primary',
              onclick: () => this.handlers.onCollectNew()
            },
            icon('download-simple'),
            COLLECT
          )
      ),
      missing
        ? el(
          'div',
          { class: 'banner banner-alert', role: 'alert' },
          icon('warning-circle'),
          el('span', { class: 'banner-words meta', text: NO_SUCH_RUN })
        )
        : null,
      refusal === null
        ? null
        : refusalNotice({ said: NOT_DELETED, failure: refusal }),
      empty
        ? emptyState(() => this.handlers.onCollectNew())
        : el(
          'div',
          { class: 'runs-list' },
          runs.map((run) => this.row(run))
        )
    );
  }

  /** Return one run's row.
   *
   * @param {Object} run A run from the API.
   * @returns {HTMLElement} The row.
   */
  row(run) {
    const { info, callout } = runIdCallout(run, runLabel(run));

    /* The run ID opens below the row, and is as wide as the row. */
    return el(
      'div',
      { class: 'runs-row-group' },
      el(
        'div',
        { class: 'row-card runs-row' },
        el(
          'a',
          {
            class: 'runs-row-open',
            href: this.handlers.pathForRun(run.id),
            onclick: (event) => {
              if (!plainClick(event)) {
                return;
              }

              event.preventDefault();
              this.handlers.onOpenRun(run.id);
            }
          },
          el('span', { class: 'runs-row-label', text: runLabel(run) }),
          el('span', {
            class: 'runs-row-meta muted micro',
            text: metaText(run)
          })
        ),
        el(
          'span',
          { class: 'runs-row-side' },
          info,
          runStatusTag(run),
          run.mayDelete
            ? el(
              'button',
              {
                type: 'button',
                class: 'btn btn-icon btn-ghost runs-row-delete',
                disabled: this.state.busy,
                'aria-label': `${DELETE_LABEL} ${runLabel(run)}`,
                title: DELETE_LABEL,
                onclick: () => this.confirmDelete(run)
              },
              icon('trash')
            )
            : null
        )
      ),
      callout
    );
  }

  /** Open the dialog to delete a run.
   *
   * @param {Object} run The run the control was pressed on.
   * @returns {void}
   */
  confirmDelete(run) {
    const dialog = deleteDialog(
      { run },
      {
        onConfirm: () => this.remove(run),
        onCancel: () => undefined
      }
    );

    dialog.open(document.body);
  }

  /** Delete a run and read the list again.
   *
   * Read the list again after a deletion, because other runs may have
   * changed.
   *
   * **Read it again after a refusal too**, because the run changed
   * after the list was read.
   *
   * @param {Object} run The run to delete.
   * @returns {Promise<void>} When it has gone, or been refused.
   */
  async remove(run) {
    this.state.busy = true;
    this.state.refusal = null;
    this.draw();

    try {
      await deleteRun(run.id);

      this.handlers.onChanged();

      return;
    } catch (error) {
      this.state.refusal = error;
    }

    try {
      this.state.runs = await listRuns();
    } catch {
      /* If the list cannot be read, keep the current rows and show the
       * refusal. */
    }

    this.state.busy = false;
    this.draw();
  }
}
