/* The top of the review screen, with the run, its revisions, and its
 * actions.
 *
 * 'Collect again' opens the drawer, which shows the number of changes
 * that would be discarded.
 */

import { changesNow } from './changelog.js';
import { el, icon } from '../dom.js';
import { runIdCallout } from '../runid.js';
import { counted, moment, windowText } from '../format.js';
import { Popover } from '../popover.js';
import { filled, phrase } from '../phrases.js';

/* The tab labels. The second tab also has a count. A run that has sent
 * shifts uses 'SHIFTS_TAB_SENT' for the first. */
const SHIFTS_TAB = 'Shifts to Create';
const SHIFTS_TAB_SENT = 'Events';
const UNCOLLECTED_TAB = 'Not Collected';
const SENT_TAB = 'Sent';

/* The last entry in the run picker. */
const NEW_RUN = 'Start a new run';

/* The labels of the revision picker's buttons. */
const SEAL = 'Save a revision now';
const REVERT = 'Revert';

/* The text below the list of revisions. */
const ABOUT_REVISIONS = (
  'Reverting restores an earlier revision as a new revision. Other '
  + 'revisions do not change.'
);

/* Shown instead when the run has sent shifts. */
const ABOUT_SENT_REVISIONS = (
  'This run sent shifts to Amplify, so its revisions are a record and '
  + 'cannot be restored or saved.'
);

/** Return the sentence under the run label.
 *
 * Counts the events in the table, because edits do not update
 * 'run.counts'. Other runs in the picker use 'counts', because the list
 * does not have their events.
 *
 * @param {Object} run The run being reviewed, with its events.
 * @returns {string} The text.
 */
export function metaText(run) {
  const when = moment(run.collectedAt, run.window.timezone);
  const events = run.events.length;
  const shifts = run.events.reduce(
    (total, event) => total + event.roles.length,
    0
  );

  return (
    `Collected ${when}`
    + ` · ${counted(events, 'event')}`
    + ` · ${counted(shifts, 'shift')}`
  );
}

/** Return an element with the calendar's name.
 *
 * @param {string} calendar The calendar's key, such as 'events'.
 * @returns {HTMLElement} The name.
 */
function calendarName(calendar) {
  return el('span', { class: 'run-calendar', text: calendar });
}

/** Return one run's line in the run picker.
 *
 * @param {Object} run A run from the API.
 * @param {boolean} current Whether it is the one being reviewed.
 * @param {Function} onOpen What choosing it does.
 * @param {number} events The number of events. Do not use 'run.counts'
 *     for the current run, because edits do not update it.
 * @returns {HTMLElement} The line.
 */
function runLine(run, current, onOpen, events) {
  const { info, callout } = runIdCallout(
    run,
    `${run.calendar} ${windowText(run.window)}`
  );

  /* The row has separate buttons to open the run and show its ID. */
  return el(
    'div',
    { class: 'picker-row-group' },
    el(
      'div',
      {
        class: current ? 'picker-row picker-row-current' : 'picker-row'
      },
      el(
        'button',
        {
          type: 'button',
          class: 'picker-row-main picker-row-open',
          onclick: () => onOpen(run.id)
        },
        el(
          'span',
          { class: 'picker-row-label' },
          calendarName(run.calendar),
          ` · ${windowText(run.window)}`
        ),
        el('span', {
          class: 'picker-row-meta muted micro',
          text: `${moment(run.collectedAt, run.window.timezone)}`
            + ` · ${counted(events, 'event')}`
        })
      ),
      info,
      el('span', {
        class: run.sentAt ? 'tag tag-neutral' : 'tag tag-outline',
        text: phrase('runStatus', run.status)
      })
    ),
    callout
  );
}

/** Return one revision's line in the revision picker.
 *
 * Shows the kind of revision and its number of changes.
 *
 * **The current revision has no revert button**, because reverting to
 * it would only add a copy.
 *
 * A run that has sent shifts has no revert buttons.
 *
 * @param {Object} revision A revision, as the contract lists it.
 * @param {Object} run The run, for the count on the current one.
 * @param {boolean} busy Whether a request is active.
 * @param {Function} onRevert What going back to it does.
 * @returns {HTMLElement} The line.
 */
function revisionLine(revision, run, busy, onRevert) {
  /* The current revision's count must include new edits, so use the
   * change log. Other revisions have a final count. */
  const changes = revision.current ? changesNow(run) : revision.changes;

  return el(
    'div',
    {
      class: revision.current
        ? 'picker-row picker-row-current'
        : 'picker-row'
    },
    el(
      'span',
      { class: 'picker-row-main' },
      el('span', {
        class: 'picker-row-label',
        /* Revisions from a collection do not have a source revision. */
        text: `Revision ${revision.number} · `
          + filled('revision', revision.kind, {
            number: revision.sourceRevision
          })
      }),
      el('span', {
        class: 'picker-row-meta muted micro',
        text: `${changes} change${changes === 1 ? '' : 's'} made while `
          + 'it was current'
      })
    ),
    revision.current
      ? el('span', { class: 'tag tag-outline', text: 'Current' })
      : (run.mayChange === false ? null : el(
        'button',
        {
          type: 'button',
          class: 'btn btn-ghost picker-row-action',
          disabled: busy,
          onclick: () => onRevert(revision.number)
        },
        icon('arrow-counter-clockwise'),
        REVERT
      ))
  );
}

/** Return the entry that starts a fresh run.
 *
 * Use this button to add a run. 'Collect again' uses the current run,
 * and is not available if that run sent shifts.
 *
 * @param {Function} onCollectNew What pressing it does.
 * @returns {HTMLElement} The entry.
 */
function newRunLine(onCollectNew) {
  return el(
    'button',
    {
      type: 'button',
      class: 'picker-row picker-row-new',
      onclick: onCollectNew
    },
    icon('calendar-plus'),
    NEW_RUN
  );
}

/** Return the run picker.
 *
 * @param {Object} state The screen's state.
 * @param {Function} onOpenRun What choosing a run does.
 * @param {Function} onCollectNew Opens the drawer to collect a new run.
 * @returns {HTMLElement} The picker.
 */
function runPicker(state, onOpenRun, onCollectNew) {
  const { run, runs } = state;
  const trigger = el(
    'button',
    { type: 'button', class: 'run-picker' },
    el(
      'span',
      {},
      calendarName(run.calendar),
      ` · ${windowText(run.window)}`
    ),
    icon('caret-down')
  );

  return new Popover({
    trigger,
    width: 380,
    contents: () => [
      el('span', { class: 'popover-heading muted', text: 'Runs' }),
      runs.map((each) => {
        const current = each.id === run.id;

        return runLine(
          each,
          current,
          onOpenRun,
          current ? run.events.length : each.counts.events
        );
      }),
      el('div', { class: 'popover-rule' }),
      newRunLine(onCollectNew)
    ]
  }).element;
}

/** Return the revision picker.
 *
 * @param {Object} state The screen's state.
 * @param {Object} handlers What its two actions do.
 * @param {Function} handlers.onSeal Seals the current revision.
 * @param {Function} handlers.onRevert Go back to one revision.
 * @returns {HTMLElement} The picker.
 */
function revisionPicker(state, handlers) {
  const { run, revisions, busy } = state;
  const trigger = el(
    'button',
    { type: 'button', class: 'revision-picker' },
    icon('clock-counter-clockwise'),
    `Revision ${run.currentRevision} of ${revisions.length}`,
    icon('caret-down')
  );

  return new Popover({
    trigger,
    width: 330,
    top: 30,
    contents: () => [
      el('span', { class: 'popover-heading muted', text: 'Revisions' }),
      revisions.map(
        (revision) => revisionLine(
          revision,
          run,
          busy,
          handlers.onRevert
        )
      ),
      el('div', { class: 'popover-rule' }),
      run.mayChange === false ? null : el(
        'button',
        {
          type: 'button',
          class: 'picker-row picker-row-new',
          /* A run with no revisions cannot be sealed. */
          disabled: busy || revisions.length === 0,
          onclick: handlers.onSeal
        },
        icon('bookmark-simple'),
        SEAL
      ),
      el('p', {
        class: 'popover-note muted micro',
        text: run.mayChange === false ? ABOUT_SENT_REVISIONS : ABOUT_REVISIONS
      })
    ]
  }).element;
}

/** Return the tab control.
 *
 * Only a run that has sent shifts has the Sent tab.
 *
 * @param {Object} state The screen's state.
 * @param {Function} onView What changing tab does.
 * @returns {HTMLElement} The control.
 */
function tabs(state, onView) {
  const uncollected = state.run.counts.uncollected;
  const sent = Boolean(state.run.sentAt);

  return el(
    'div',
    { class: 'seg', role: 'tablist', 'aria-label': 'What to look at' },
    el(
      'button',
      {
        type: 'button',
        class: 'seg-opt',
        role: 'tab',
        'aria-selected': String(state.view === 'shifts'),
        'aria-pressed': String(state.view === 'shifts'),
        onclick: () => onView('shifts')
      },
      state.run.mayChange === false ? SHIFTS_TAB_SENT : SHIFTS_TAB
    ),
    el(
      'button',
      {
        type: 'button',
        class: 'seg-opt',
        role: 'tab',
        'aria-selected': String(state.view === 'uncollected'),
        'aria-pressed': String(state.view === 'uncollected'),
        onclick: () => onView('uncollected')
      },
      UNCOLLECTED_TAB,
      uncollected > 0
        ? el('span', {
          class: 'tag tag-neutral mono',
          text: String(uncollected)
        })
        : null
    ),
    sent
      ? el(
        'button',
        {
          type: 'button',
          class: 'seg-opt',
          role: 'tab',
          'aria-selected': String(state.view === 'sent'),
          'aria-pressed': String(state.view === 'sent'),
          onclick: () => onView('sent')
        },
        SENT_TAB
      )
      : null
  );
}

/** Return the review screen's header.
 *
 * @param {Object} state The screen's state.
 * @param {Object} handlers The event handlers.
 * @returns {HTMLElement} The header.
 */
export function reviewHeader(state, handlers) {
  const { run } = state;

  return el(
    'header',
    { class: 'run-header' },
    el(
      'div',
      { class: 'run-header-main' },
      el(
        'div',
        { class: 'run-header-top' },
        runPicker(state, handlers.onOpenRun, handlers.onCollectNew),
        run.sentAt
          ? el('span', {
            class: 'tag tag-accent',
            text: phrase('runStatus', run.status)
          })
          : null,
        tabs(state, handlers.onView)
      ),
      el('p', { class: 'run-meta muted meta', text: metaText(run) }),
      revisionPicker(state, handlers)
    ),
    el(
      'div',
      { class: 'run-header-actions' },

      /* A partly sent run has the second button but not the first. */
      run.mayChange === false ? null : el(
        'button',
        {
          type: 'button',
          class: 'btn btn-secondary',
          onclick: handlers.onCollectAgain
        },
        icon('arrows-clockwise'),
        'Collect again'
      ),
      run.maySend === false ? null : el(
        'button',
        {
          type: 'button',
          class: 'btn btn-primary',
          onclick: handlers.onPreview
        },
        icon('arrow-right'),
        run.sentAt ? 'Finish sending' : 'Preview shifts'
      )
    )
  );
}
