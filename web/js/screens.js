/* The two screens that are not a reading of one run.
 *
 * The messages for when there are no runs, and for when the runs cannot
 * be read. Do not show the first message if the request failed.
 */

import { el, icon } from './dom.js';

/* The steps to create a run. */
const STEPS = [
  [
    'number-circle-one',
    'Choose a calendar and a date range, and start a run.'
  ],
  [
    'number-circle-two',
    'star-pass collects the events and prepares their shifts.'
  ],
  [
    'number-circle-three',
    'Review and edit the shifts, and send them to Amplify.'
  ]
];

/* The default heading for a failed request. */
const NO_RUNS = 'The runs could not be read';

const LEDE = (
  'A run contains events from the League Calendar, converted to '
  + 'volunteer shifts that you may review and send to Amplify.'
);

/** Return the screen shown when no run has been collected yet.
 *
 * @param {Function} onCollect What the button does.
 * @returns {HTMLElement} The screen.
 */
export function emptyState(onCollect) {
  return el(
    'div',
    { class: 'empty' },
    el(
      'div',
      { class: 'empty-inner' },
      icon('calendar-plus'),
      el('h1', { text: 'There Are No Runs' }),
      el('p', { class: 'empty-lede muted meta', text: LEDE }),
      el(
        'div',
        { class: 'steps card elev-sm' },
        STEPS.map(([glyph, words]) => el(
          'span',
          { class: 'step' },
          icon(glyph),
          el('span', { class: 'muted', text: words })
        ))
      ),
      el(
        'button',
        {
          type: 'button',
          class: 'btn btn-primary self-start',
          onclick: onCollect
        },
        icon('download-simple'),
        'Start a new run'
      )
    )
  );
}

/** Return the message for a failed request.
 *
 * Shows the reference if there is one. An error with a status of 500 or
 * above has no reason.
 *
 * The caller supplies the heading.
 *
 * Shows a retry button if the caller supplies 'onRetry'.
 *
 * @param {ApiError} error What went wrong.
 * @param {string} [heading] What could not be read.
 * @param {Function} [onRetry] Sends the request again.
 * @returns {HTMLElement} The screen.
 */
export function failureState(error, heading = NO_RUNS, onRetry = null) {
  return el(
    'section',
    { class: 'failure', role: 'alert' },
    el('h2', { text: heading }),
    el('p', { class: 'meta', text: error.detail }),
    error.reference
      ? el(
        'p',
        { class: 'failure-reference muted' },
        'Reference ID ',
        el('span', { class: 'mono', text: error.reference })
      )
      : null,
    onRetry === null
      ? null
      : el(
        'button',
        {
          type: 'button',
          class: 'btn btn-primary self-start',
          onclick: onRetry
        },
        icon('arrow-clockwise'),
        'Try again'
      )
  );
}
