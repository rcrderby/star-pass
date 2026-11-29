/* Shows the preview of a send.
 *
 * **The preview request checks Amplify for existing shifts.**
 * `willCreate` does not include them, and `skipped` lists them. The
 * loading icon is shown during this request, and "Check again" repeats
 * it.
 *
 * Use only the numbers from the API. Do not calculate them from the
 * events, because they could be different from the send.
 */

import { el, icon } from '../dom.js';
import { counted, shortDay } from '../format.js';
import { phrase } from '../phrases.js';

/* The columns, in the order the design gives them. */
const HEADERS = ['Opportunity', 'New shifts', 'Dates'];

/* The date text for an opportunity with no new shifts. */
const NOTHING_LEFT = 'Already in Amplify';

/* The messages while the preview loads, and when it fails. Show the
 * service's reason, because this screen does not know which service
 * failed. */
const CHECKING = 'Checking Amplify first';
const CHECK_FAILED = (
  'The check for existing shifts in Amplify was unsuccessful. You may '
  + 'not send this run until the check succeeds.'
);

/* The message when all of the shifts are already in Amplify. This is
 * not an error. */
const NOTHING_TO_SEND = (
  'Amplify already has shifts for each line in this run.'
);

/** Return the days a row's new shifts fall on.
 *
 * @param {Object} row One preview row.
 * @returns {string} One date, the first and last dates, or the text for
 *     no new shifts.
 */
function datesText(row) {
  if (row.firstDate === null || row.lastDate === null) {
    return NOTHING_LEFT;
  }

  return row.firstDate === row.lastDate
    ? shortDay(row.firstDate)
    : `${shortDay(row.firstDate)} to ${shortDay(row.lastDate)}`;
}

/** Return the text for an opportunity's existing shifts.
 *
 * @param {Object} row One preview row.
 * @returns {HTMLElement|null} The text, or null.
 */
function skippedNote(row) {
  if (row.alreadyInAmplify === 0) {
    return null;
  }

  const shifts = counted(row.alreadyInAmplify, 'shift');
  const verb = row.alreadyInAmplify === 1 ? 'is' : 'are';

  return el('span', {
    class: 'preview-existing note',
    text: `${shifts} ${verb} already in Amplify`
  });
}

/** Return one opportunity's row.
 *
 * @param {Object} row One preview row.
 * @returns {HTMLElement} The row.
 */
function previewRow(row) {
  return el(
    'tr',
    {},
    el(
      'td',
      {},
      el(
        'span',
        { class: 'preview-opportunity' },
        el('span', { text: row.title === null ? row.needId : row.title }),
        skippedNote(row)
      )
    ),
    el('td', { class: 'mono', text: String(row.willCreate) }),
    el('td', { class: 'mono muted', text: datesText(row) })
  );
}

/** Return the sentence under the heading.
 *
 * Includes the new shifts, the events that block the send, and the
 * shifts already in Amplify.
 *
 * @param {Object} preview A preview from the API.
 * @returns {string} The line.
 */
export function summaryLine(preview) {
  const { totals, rows } = preview;
  const parts = [
    `${counted(totals.willCreate, 'shift')} across `
    + `${counted(rows.length, 'opportunity', 'opportunities')}.`
  ];

  if (totals.blockingEvents) {
    const events = counted(totals.blockingEvents, 'event');
    const one = totals.blockingEvents === 1;
    const become = one ? 'a shift' : 'shifts';

    parts.push(
      `${events} cannot become ${become}. You may not send this run `
      + `until ${one ? 'it is' : 'they are'} fixed.`
    );
  }

  if (totals.alreadyInAmplify) {
    const shifts = counted(totals.alreadyInAmplify, 'shift');
    const verb = totals.alreadyInAmplify === 1 ? 'is' : 'are';

    parts.push(`${shifts} ${verb} already in Amplify and left out.`);
  }

  return parts.join(' ');
}

/** Return why the send button is not available.
 *
 * Has one sentence for each reason in the preview.
 *
 * @param {Object} preview A preview from the API.
 * @returns {string} The text, or an empty string if nothing blocks the
 *     send.
 */
export function blockedReason(preview) {
  if (preview.totals.blockingEvents === 0) {
    return preview.totals.willCreate === 0 ? NOTHING_TO_SEND : '';
  }

  const byReason = new Map();

  for (const blocker of preview.blockers) {
    byReason.set(blocker.reason, (byReason.get(blocker.reason) || 0) + 1);
  }

  return [...byReason]
    .map(([reason, count]) => {
      const verb = count === 1 ? 'has' : 'have';

      return `${counted(count, 'event')} ${verb} `
        + `${phrase('blocker', reason)}.`;
    })
    .join(' ');
}

/* The styles for each check. **Only use the problem style for
 * problems.** Existing shifts, repeated events, and shortened shifts
 * are not problems. */
const GOOD = { class: 'check', glyph: 'check-circle' };
const NOTED = { class: 'check check-noted', glyph: 'info' };
const BAD = { class: 'check check-bad', glyph: 'warning-circle' };

/** Return one line of the Checks card.
 *
 * @param {Object} kind One of `GOOD`, `NOTED` or `BAD`.
 * @param {string} words The check's text.
 * @param {string} [glyph] An icon to use in place of the style's icon.
 * @returns {HTMLElement} The line.
 */
function check(kind, words, glyph = null) {
  return el(
    'span',
    { class: kind.class },
    icon(glyph === null ? kind.glyph : glyph),
    el('span', { text: words })
  );
}

/** Return the checks, in order.
 *
 * Always shows every check, including those with no problems.
 *
 * @param {Object} preview A preview from the API.
 * @param {Object} run The run, which has its shortened shifts and
 *     changes. These are not in the preview.
 * @returns {Array<HTMLElement>} The lines.
 */
export function checks(preview, run) {
  const { totals } = preview;
  const endsFirst = preview.blockers.filter(
    (blocker) => blocker.reason === 'ends_before_start'
  ).length;
  const capped = run.events.filter(
    (event) => event.cappedAt !== null
  ).length;
  const changes = run.log.filter(
    (entry) => entry.revision === run.currentRevision
  ).length;

  return [
    totals.alreadyInAmplify === 0
      ? check(GOOD, 'None of these shifts is in Amplify yet')
      : check(
        NOTED,
        `${counted(totals.alreadyInAmplify, 'shift')} `
        + `${totals.alreadyInAmplify === 1 ? 'is' : 'are'} already in `
        + 'Amplify'
      ),
    totals.blockingEvents === 0
      ? check(GOOD, 'Every event can become a shift')
      : check(
        BAD,
        `${counted(totals.blockingEvents, 'event')} cannot become `
        + `${totals.blockingEvents === 1 ? 'a shift' : 'shifts'}`
      ),
    endsFirst === 0
      ? check(GOOD, 'Every shift ends after it starts')
      : check(
        BAD,
        `${counted(endsFirst, 'shift')} `
        + `${endsFirst === 1 ? 'ends' : 'end'} before `
        + `${endsFirst === 1 ? 'it starts' : 'they start'}`
      ),
    totals.repeatedRows === 0
      ? check(GOOD, 'No repeated rows')
      : check(
        NOTED,
        `${counted(totals.repeatedRows, 'repeated row')} will not create `
        + `${totals.repeatedRows === 1 ? 'a new shift' : 'new shifts'}`,
        'copy'
      ),
    capped === 0
      ? check(GOOD, 'Every shift fits the length its opportunity allows')
      : check(
        NOTED,
        `${counted(capped, 'shift')} will be created shorter than `
        + `${capped === 1 ? 'its' : 'their'} calendar length, to fit `
        + `${capped === 1 ? 'its' : 'their'} opportunity`
      ),
    check(
      GOOD,
      `${counted(changes, 'change')} recorded in this review`,
      'clock-counter-clockwise'
    )
  ];
}

/** Return the card beside the table.
 *
 * @param {Object} preview A preview from the API.
 * @param {Object} run The run being previewed.
 * @returns {HTMLElement} The card.
 */
export function checksCard(preview, run) {
  return el(
    'div',
    { class: 'card elev-sm' },
    el('span', { class: 'card-kicker muted', text: 'Checks' }),
    el('div', { class: 'checks' }, checks(preview, run))
  );
}

/** Return the table of opportunities.
 *
 * @param {Object} preview A preview from the API.
 * @returns {HTMLElement} The table, or what stands in for an empty one.
 */
export function previewTable(preview) {
  if (preview.rows.length === 0) {
    return el('p', {
      class: 'muted meta',
      text: 'This run asks for no shifts at all.'
    });
  }

  return el(
    'table',
    { class: 'table preview-table' },
    el(
      'thead',
      {},
      el(
        'tr',
        {},
        HEADERS.map((heading) => el('th', { text: heading }))
      )
    ),
    el('tbody', {}, preview.rows.map(previewRow))
  );
}

/** Return the row of controls under the table.
 *
 * The button opens the confirmation dialog, which has the number of
 * shifts.
 *
 * @param {Object} state The screen's state.
 * @param {Object} handlers The event handlers.
 * @returns {HTMLElement} The controls.
 */
export function previewActions(state, handlers) {
  const { preview, reading, failure } = state;
  const willCreate = preview === null ? 0 : preview.totals.willCreate;
  const reason = preview === null ? '' : blockedReason(preview);

  return el(
    'div',
    { class: 'preview-actions' },
    el(
      'button',
      {
        type: 'button',
        class: 'btn btn-primary',
        disabled: preview === null || willCreate === 0 || reason !== '',
        onclick: handlers.onConfirm
      },

      /* Do not use "Send" in this label, because the button only opens
       * the confirmation dialog. */
      icon('magnifying-glass'),
      'Review this send'
    ),
    el(
      'button',
      {
        type: 'button',
        class: 'btn btn-secondary',
        onclick: handlers.onBack
      },
      'Back to review'
    ),
    reading
      ? el(
        'span',
        { class: 'muted meta checking' },
        icon('circle-notch'),
        el('span', { text: CHECKING })
      )
      : null,
    failure === null
      ? null
      : el(
        'span',
        { class: 'preview-failed meta' },
        icon('warning-circle'),
        el(
          'span',
          { class: 'failed-words' },
          el('span', { text: `${CHECK_FAILED} ${failure.detail}` }),
          failure.reference
            ? el(
              'span',
              { class: 'muted micro failure-reference' },
              'Reference ID ',
              el('span', { class: 'mono', text: failure.reference })
            )
            : null
        ),
        el(
          'button',
          {
            type: 'button',
            class: 'btn btn-secondary',
            onclick: handlers.onReread
          },
          icon('arrows-clockwise'),
          'Check again'
        )
      ),
    reason === ''
      ? null
      : el(
        'span',
        { class: 'preview-blocked meta' },
        icon('warning-circle'),
        el('span', { text: reason })
      )
  );
}
