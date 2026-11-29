/* A run's change log, newest to oldest.
 *
 * Shows the change log from the API, so that all clients show the same
 * entries.
 *
 * **Each entry has an action and its values, and not its text.** This
 * file creates the text, and shows names in place of IDs.
 */

import { el, icon } from '../dom.js';
import { counted, moment } from '../format.js';
import { filled, phrase } from '../phrases.js';

/* The message when there are no changes. */
const NOTHING_YET = (
  'This run has no changes. Your changes will display here.'
);

/* The message when the run has sent shifts. */
const NOTHING_CHANGED = 'This run was sent with no changes.';

/** Return the number of changes in the current revision.
 *
 * Counts the change log's entries, which include new edits. Use this
 * only for the current revision. Other revisions have a final count.
 *
 * The toolbar and the revision picker both use this count.
 *
 * @param {Object} run The run, with its change log.
 * @returns {number} The number of changes.
 */
export function changesNow(run) {
  return run.log.filter(
    (entry) => entry.revision === run.currentRevision
  ).length;
}

/** Return the text for an entry's events.
 *
 * Shows the title of one event, or the number of events. Only an entry
 * for one event has a title.
 *
 * @param {Object} entry The change log entry.
 * @returns {string} The title in quotes, or the number of events.
 */
function subjectOf(entry) {
  if (entry.subject !== null) {
    return filled('logSubject', 'one', { title: entry.subject });
  }

  return filled('logSubject', 'many', { count: entry.subjectCount });
}

/** Return an entry's text.
 *
 * Shows the names of categories and opportunities, or their IDs if the
 * run does not have their names.
 *
 * @param {Object} entry The change log entry.
 * @param {Object} context The table's data and event handlers.
 * @returns {string} The text.
 */
function wordsOf(entry, context) {
  const category = context.categoriesByKey.get(entry.category);
  const opportunity = context.opportunities.get(entry.needId);

  return filled('logAction', entry.action, {
    subject: subjectOf(entry),
    category: category ? category.label : entry.category,
    opportunity: opportunity
      ? opportunity.title
      : filled('logValue', 'unknownOpportunity', { needId: entry.needId }),
    time: entry.shiftTime,
    /* These values include a noun, such as `1 volunteer slot`. */
    slots: counted(entry.slots, 'volunteer slot'),
    minutes: counted(Math.abs(entry.minutes), 'minute'),
    direction: phrase('logDirection', entry.minutes > 0 ? 'later' : 'earlier')
  });
}

/** Return a change log entry.
 *
 * @param {Object} entry The change log entry.
 * @param {Object} context The table's data and event handlers.
 * @param {string} timeZone The run's time zone.
 * @returns {HTMLElement} The entry.
 */
function logEntry(entry, context, timeZone) {
  return el(
    'li',
    { class: 'log-entry' },
    el('span', {
      class: 'log-entry-words meta',
      text: wordsOf(entry, context)
    }),
    el('span', {
      class: 'log-entry-meta muted micro mono',
      text: `${moment(entry.loggedAt, timeZone)} · revision ${entry.revision}`
    })
  );
}

/** Return the change log panel.
 *
 * @param {Object} state The screen's state.
 * @param {Object} context The table's data, which has the names to
 *     show.
 * @param {Function} onClose Closes the panel.
 * @returns {HTMLElement} The panel.
 */
export function changeLogPanel(state, context, onClose) {
  const { run } = state;
  const entries = [...run.log].reverse();

  return el(
    'aside',
    { class: 'log-panel card elev-md', 'aria-label': 'Change log' },
    el(
      'div',
      { class: 'log-panel-head' },
      el('h2', { class: 'log-panel-title', text: 'Change Log' }),
      el(
        'button',
        {
          type: 'button',
          class: 'btn btn-ghost btn-icon',
          'aria-label': 'Close the change log',
          onclick: onClose
        },
        icon('x')
      )
    ),
    entries.length === 0
      ? el('p', {
        class: 'muted meta',
        text: run.mayChange === false ? NOTHING_CHANGED : NOTHING_YET
      })
      : el(
        'ol',
        { class: 'log-entries' },
        entries.map(
          (entry) => logEntry(entry, context, run.window.timezone)
        )
      )
  );
}
