/* The service's settings and retention periods.
 *
 * Shows the values from `GET /v1/config`. Do not calculate any of them.
 *
 * **Do not add a column for a setting's source**, because the API does
 * not return it.
 *
 * This file has the text for each value.
 */

import { el, icon } from '../dom.js';
import { counted } from '../format.js';

/* The text for an empty search term, which returns every event. */
const EVERYTHING = 'All events';

/* The text for an empty list. */
const NOTHING = '—';

/* How a list of terms is joined. */
const TERM_GAP = ', ';

/* The text below the table, which explains that the time zone is the
 * service's. */
const TIMEZONE_NOTE = (
  'Runs use this time zone to read and display League Calendar events.'
);

/* The note under the calendars table, one line per sentence. */
const SEARCH_NOTE = [
  'Each search term is a separate request to the League Calendar.',
  'Events that do not match a search term are not collected. You may '
    + 'add them to a run from its "Not Collected" tab.'
];

/* Each setting's name, and a function to format its value. */
const SETTINGS = [
  {
    name: 'Time zone',
    value: (config) => config.timezone
  },
  {
    name: 'Match threshold',
    value: (config) => `${config.matchThreshold} of 100`
  },
  {
    name: 'Filtered event titles',
    value: (config) => config.excludedTitleTerms.join(TERM_GAP) || NOTHING
  }
];

/* Each type of data, its retention period, and why it is kept.
 * Unmatched titles are also removed when the data model matches them. */
const STORES = [
  {
    name: 'Job logs',
    kept: (retention) => `${counted(retention.jobLogDays, 'day')} after the `
      + 'job finishes',
    note: 'The job itself remains.'
  },
  {
    name: 'Revisions',
    kept: (retention) => `${counted(retention.revisionDays, 'day')} after `
      + 'a run was last changed',
    note: 'The first revision and the current revision remain.'
  },
  {
    name: 'Unmatched titles',
    kept: (retention) => `${counted(retention.unmatchedTitleDays, 'day')} `
      + 'after a title was last seen, or after the data model matches it',
    note: 'To match a title, add an alias to models/shift_info.yml.'
  },
  {
    name: 'Sent shifts',
    kept: () => 'Indefinitely',
    note: 'Sent shifts are retained to prevent duplicate shifts.'
  }
];

/** Return what one calendar's window is searched for.
 *
 * @param {Object} calendar A calendar, as the configuration lists it.
 * @returns {string} The terms, or what an empty one means.
 */
function searchedFor(calendar) {
  const terms = calendar.searchTerms.filter((term) => term !== '');

  if (terms.length === 0) {
    return EVERYTHING;
  }

  return terms.map((term) => `"${term}"`).join(TERM_GAP);
}

/** Return a two-column table of names and values.
 *
 * @param {string} heading What the first column is called.
 * @param {string} second What the second column is called.
 * @param {Array<Array<string>>} rows The pairs, in order.
 * @returns {HTMLElement} The table.
 */
function pairTable(heading, second, rows) {
  return el(
    'table',
    /* Use the same table style as the preview. `settings-table` sets
     * the column widths. */
    { class: 'table settings-table' },
    el(
      'thead',
      {},
      el(
        'tr',
        {},
        el('th', { text: heading }),
        el('th', { text: second })
      )
    ),
    el(
      'tbody',
      {},
      rows.map(([name, value]) => el(
        'tr',
        {},
        el('td', { text: name }),
        el('td', { class: 'mono settings-value', text: value })
      ))
    )
  );
}

/** Return the note under a table, saying what it means.
 *
 * @param {...string} lines The sentences, each on its own line.
 * @returns {HTMLElement} The note.
 */
function tableNote(...lines) {
  return el(
    'p',
    { class: 'settings-table-note muted note' },
    icon('info'),
    el(
      'span',
      { class: 'settings-table-note-lines' },
      lines.map((line) => el('span', { text: line }))
    )
  );
}

/** Return the settings this service resolved.
 *
 * @param {Object} config What the deployment was configured with.
 * @returns {Array<Node>} The two tables and what they mean.
 */
export function resolvedSettings(config) {
  return [
    pairTable(
      'Setting',
      'Value',
      SETTINGS.map((setting) => [setting.name, setting.value(config)])
    ),
    tableNote(TIMEZONE_NOTE),
    el('h3', { class: 'settings-subheading', text: 'Calendars' }),
    pairTable(
      'Calendar',
      'Search terms',
      config.calendars.map(
        (calendar) => [calendar.key, searchedFor(calendar)]
      )
    ),
    tableNote(...SEARCH_NOTE)
  ];
}

/** Return the retention period for each type of data.
 *
 * @param {Object} retention The retention periods from the API.
 * @returns {HTMLElement} The rows.
 */
export function stateRows(retention) {
  return el(
    'div',
    { class: 'settings-stores' },
    STORES.map((store) => el(
      'div',
      { class: 'row-card settings-store' },
      el(
        'div',
        {},
        el('div', { class: 'settings-store-name', text: store.name }),
        el('span', {
          class: 'mono muted note',
          text: store.kept(retention)
        })
      ),
      el('span', { class: 'muted meta settings-store-note', text: store.note })
    ))
  );
}
