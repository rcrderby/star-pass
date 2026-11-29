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
    'The application reads event data and prepares shifts.'
  ],
  [
    'number-circle-three',
    'Review the shifts, make edits, and send them to Amplify.'
  ]
];

/* The default heading for a failed request. */
const NO_RUNS = 'This page could not load your runs';

const LEDE = (
  'A run is data collected from events in the League Calendar '
  + 'converted to volunteer shifts that you can review and send to '
  + 'Amplify.'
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
      el('h1', { text: 'No Runs Yet' }),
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
