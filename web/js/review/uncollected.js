/* The Not Collected tab, with the events that were not collected and
 * their reasons.
 *
 * Uses the stored results of the collection. To update them, collect
 * the run again.
 *
 * **Use `addable` to show the Add button**, so that it matches what the
 * API allows. An added event stays in the list, because reverting to
 * revision 1 removes it from the run.
 *
 * The unmatched titles are not part of the run. They are removed when
 * the data model matches them.
 */

import { el, icon } from '../dom.js';
import { moment, shortDay } from '../format.js';
import { phrase } from '../phrases.js';

/* The text above the groups. */
const LEDE = (
  'These events will not become volunteer shifts. You may manually add '
  + 'events that do not match a search term to the run.'
);

/* The message when every event was collected. */
const NOTHING_LEFT_OUT = (
  'The search collected all events within the date range. Each event '
  + 'is in the "Shifts to Create" tab.'
);

/* The heading and text for the unmatched titles. */
const NOTED_HEADING = 'Noted for the Data Model';
const NOTED_NOTE = (
  'These events are recorded for the next update of the data model.'
);
const NOTHING_NOTED = (
  'No title has been noted yet, and no collection has found one.'
);

/* The labels of a row's buttons. */
const ADD = 'Add to run';
const NOTE = 'Note for the data model';
const NOTED = 'Noted for the data model';

/* The text for an event with no title or no date. */
const NO_TITLE = '(no title)';
const NO_DATE = 'No date';

/* The text for an event with a date and no times. */
const ALL_DAY = 'All-day';

/* The reason for events that the search terms did not return. Use it
 * only to show the search terms. Do not use it to show the Add button,
 * which uses `addable`. */
const SEARCH_REASON = 'search';

/** Return what one title and calendar are keyed by.
 *
 * Uses both the calendar and the title, because each calendar has its
 * own categories.
 *
 * Use this for both adding and checking keys.
 *
 * @param {string} calendar Which calendar it was seen in.
 * @param {string} title The title.
 * @returns {string} A key for a Set.
 */
export function notedKey(calendar, title) {
  return JSON.stringify([calendar, title]);
}

/** Return the date and times of an uncollected event.
 *
 * @param {Object} event One row of a group.
 * @returns {string} The date, and any times.
 */
function whenText(event) {
  const day = event.date === null ? NO_DATE : shortDay(event.date, true);

  if (event.calendarStart === null || event.calendarEnd === null) {
    return `${day} · ${ALL_DAY}`;
  }

  return `${day} · ${event.calendarStart} to ${event.calendarEnd}`;
}

/** Return the line naming what a calendar is searched for.
 *
 * Shown only with the 'search' reason, and only if the calendar has
 * search terms. An empty search term returns every event.
 *
 * @param {Object} state The screen's state.
 * @returns {HTMLElement|null} The search terms, or null.
 */
function searchTermsLine(state) {
  const calendar = state.config.calendars.find(
    (each) => each.key === state.run.calendar
  );
  const terms = calendar === undefined
    ? []
    : calendar.searchTerms.filter((term) => term !== '');

  if (terms.length === 0) {
    return null;
  }

  return el(
    'p',
    { class: 'uncollected-terms muted note' },
    icon('magnifying-glass'),
    el('span', {
      text: `The ${state.run.calendar} calendar is searched for `
        + `${terms.map((term) => `"${term}"`).join(', ')}.`
    })
  );
}

/** Return one row of one group.
 *
 * @param {Object} event The event, as the contract lists it.
 * @param {Object} state The screen's state.
 * @param {Object} handlers The event handlers.
 * @returns {HTMLElement} The row.
 */
function uncollectedRow(event, state, handlers) {
  /* An event with no title cannot be recorded, so do not show the
   * button. */
  const noted = event.title === null
    ? false
    : state.notedKeys.has(notedKey(state.run.calendar, event.title));

  return el(
    'div',
    { class: 'row-card uncollected-row' },
    el('span', {
      class: event.title === null
        ? 'uncollected-title muted'
        : 'uncollected-title',
      text: event.title === null ? NO_TITLE : event.title
    }),
    el('span', {
      class: 'uncollected-when mono muted note',
      text: whenText(event)
    }),
    el(
      'span',
      { class: 'uncollected-actions' },
      event.title === null
        ? null
        : el(
          'button',
          {
            type: 'button',
            class: 'btn btn-ghost',
            disabled: state.busy || noted,
            onclick: () => handlers.onNote(event.title)
          },
          icon(noted ? 'check' : 'note-pencil'),
          noted ? NOTED : NOTE
        ),
      event.addable
        ? el(
          'button',
          {
            type: 'button',
            class: 'btn btn-secondary',
            disabled: state.busy,
            onclick: () => handlers.onAdd(event.id)
          },
          icon('plus'),
          ADD
        )
        : null
    )
  );
}

/** Return one reason's section.
 *
 * @param {Object} group A group, as the contract lists it.
 * @param {Object} state The screen's state.
 * @param {Object} handlers The event handlers.
 * @returns {HTMLElement} The section.
 */
function uncollectedGroup(group, state, handlers) {
  return el(
    'section',
    { class: 'uncollected-group' },
    el(
      'div',
      { class: 'uncollected-head' },
      el('h4', { text: phrase('uncollected', group.reason) }),
      el('span', {
        class: 'mono muted meta',
        text: String(group.events.length)
      })
    ),
    el('p', {
      class: 'uncollected-note muted note',
      text: phrase('uncollectedNote', group.reason)
    }),
    group.reason === SEARCH_REASON ? searchTermsLine(state) : null,
    el(
      'div',
      { class: 'uncollected-rows' },
      group.events.map(
        (event) => uncollectedRow(event, state, handlers)
      )
    )
  );
}

/** Return the row for an unmatched title.
 *
 * Shows the title's calendar and number of sightings.
 *
 * @param {Object} entry An entry, as the contract lists it.
 * @param {string} timeZone The zone the service reads its dates in.
 * @returns {HTMLElement} The row.
 */
function notedRow(entry, timeZone) {
  const seen = entry.timesSeen;

  return el(
    'div',
    { class: 'row-card noted-row' },
    el('span', { class: 'uncollected-title', text: entry.title }),
    el('span', {
      class: 'uncollected-when muted note',
      text: `Seen in the ${entry.calendar} calendar`
    }),
    el('span', {
      class: 'uncollected-seen mono muted note',
      text: `${seen} sighting${seen === 1 ? '' : 's'},`
        + ` most recent ${moment(entry.lastSeen, timeZone)}`
    })
  );
}

/** Return the section listing what has been noted.
 *
 * @param {Object} state The screen's state.
 * @returns {HTMLElement} The section.
 */
function notedSection(state) {
  return el(
    'section',
    { class: 'uncollected-group uncollected-noted' },
    el(
      'div',
      { class: 'uncollected-head' },
      el('h4', { text: NOTED_HEADING }),
      el('span', {
        class: 'mono muted meta',
        text: String(state.noted.length)
      })
    ),
    el('p', { class: 'uncollected-note muted note', text: NOTED_NOTE }),
    state.noted.length === 0
      ? el('p', { class: 'muted meta', text: NOTHING_NOTED })
      : el(
        'div',
        { class: 'uncollected-rows' },
        state.noted.map(
          (entry) => notedRow(entry, state.config.timezone)
        )
      )
  );
}

/** Return the Not collected tab.
 *
 * @param {Object} state The screen's state.
 * @param {Object} handlers The event handlers.
 * @param {Function} handlers.onAdd Pull one event into the run.
 * @param {Function} handlers.onNote Record one title for the model.
 * @returns {Array<Node>} The tab's contents.
 */
export function uncollectedView(state, handlers) {
  return [
    el('p', { class: 'uncollected-lede muted meta', text: LEDE }),
    state.uncollected.length === 0
      ? el('p', { class: 'muted meta', text: NOTHING_LEFT_OUT })
      : el(
        'div',
        { class: 'uncollected-groups' },
        state.uncollected.map(
          (group) => uncollectedGroup(group, state, handlers)
        )
      ),
    notedSection(state)
  ];
}
