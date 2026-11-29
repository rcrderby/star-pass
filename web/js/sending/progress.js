/* A send as it happens, and as it is picked back up.
 *
 * **The user can leave during a send**, because it runs in the service.
 * The job's events have all of this screen's data.
 *
 * Use the total from `sending_started`. Do not read a preview during a
 * send, because the send is writing to Amplify.
 *
 * Each row is updated when its opportunity starts and when it finishes.
 * If there is a preview, it has the opportunities that have not
 * started.
 */

import { el, icon } from '../dom.js';
import { counted } from '../format.js';

/* The states of a row. Every row starts as `waiting`. */
const WAITING = 'waiting';
const SENDING = 'sending';
const DONE = 'done';
const FAILED = 'failed';
const UNKNOWN = 'unknown';

/* The text and icon for each state. `done` shows the number of created
 * shifts.
 *
 * Use `unknown` for an interrupted send, and **not** `failed`. Amplify
 * may have created the shifts before the service stopped. The next send
 * checks for them. */
const STATES = {
  [WAITING]: { words: 'Waiting', glyph: 'circle-dashed' },
  [SENDING]: { words: 'Sending', glyph: 'circle-notch' },
  [DONE]: { words: '', glyph: 'check-circle' },
  [FAILED]: { words: 'Failed', glyph: 'warning-circle' },
  [UNKNOWN]: { words: 'Unknown', glyph: 'info' }
};

/* The text below the heading during a send. */
const RUNNING = (
  'One request per opportunity. Leaving this page will not stop it, '
  + 'and the run remembers what is left.'
);

/* The text beside the buttons during a send, which says that it is safe
 * to leave. */
const LEAVING_IS_SAFE = (
  'Leaving is safe. The send keeps going and this page picks it back '
  + 'up.'
);

/** Return the message for opportunities that have no row. A page that
 * did not start the send has no rows for opportunities that have not
 * started. The total includes them.
 *
 * @param {number} missing How many opportunities have no row.
 * @param {number} total How many the send covers.
 * @returns {string} The line.
 */
function notReached(missing, total) {
  if (missing === 1) {
    return total === 1
      ? 'The opportunity is not listed above: the send had not reached it.'
      : `1 of the ${total} opportunities is not listed above: the send `
        + 'had not reached it.';
  }

  return `${missing} of the ${total} opportunities are not listed above: `
    + 'the send had not reached them.';
}

/* The message while a retry loads a new preview, which can take several
 * seconds. */
const RECHECKING = 'Checking Amplify before sending again';

/* The message when that preview fails. Do not send anything. Also show
 * the service's reason. */
const RECHECK_FAILED = (
  'The check for existing shifts in Amplify was unsuccessful. You may '
  + 'not send again until the check succeeds.'
);

/* The message when the connection is lost. The browser reconnects and
 * receives the events it missed. */
const RECONNECTING = (
  'Lost touch with the service for a moment. Reconnecting; the send '
  + 'itself is unaffected.'
);

/* The message for an interrupted send. Only the active opportunity's
 * result is unknown. */
const INTERRUPTED_LEDE = (
  'The service stopped while this send was running, and shifts for the '
  + 'opportunity in progress may not have been created. Resuming the '
  + 'send creates only the missing shifts.'
);

/* The label of the resume button. */
const RESUME = 'Resume the send';

/** Return the heading.
 *
 * @param {Object} state The screen's state.
 * @returns {string} The heading.
 */
export function heading(state) {
  if (state.running) {
    return 'Sending to Amplify';
  }

  if (state.interrupted) {
    return 'Send Interrupted';
  }

  return state.rows.some((row) => row.state === FAILED)
    ? 'Partly Sent'
    : 'Everything Sent';
}

/** Return the status text beside the heading.
 *
 * @param {Object} state The screen's state.
 * @returns {string} The pill.
 */
export function statusText(state) {
  if (state.running) {
    return 'Sending';
  }

  if (state.interrupted) {
    return 'Interrupted';
  }

  const done = state.rows.filter((row) => row.state === DONE).length;

  return done === state.total && state.total > 0
    ? 'Sent'
    : `${done} of ${state.total} sent`;
}

/** Return the sentence under the heading once it is over.
 *
 * @param {Object} state The screen's state.
 * @returns {string} What happened.
 */
export function outcomeText(state) {
  if (state.interrupted) {
    return INTERRUPTED_LEDE;
  }

  const failed = state.rows.filter((row) => row.state === FAILED).length;
  const created = state.rows.reduce(
    (total, row) => total + row.created,
    0
  );

  if (failed === 0) {
    return `${counted(created, 'shift')} created. Amplify received `
      + `${created === 1 ? 'the shift' : 'all shifts'} in this run.`;
  }

  return `${counted(created, 'shift')} created. `
    + `${counted(failed, 'opportunity', 'opportunities')} failed and `
    + 'created no shifts. Sending again creates only the missing shifts.';
}

/** Return the progress bar and the count beside it.
 *
 * The Content-Security-Policy does not allow style attributes, so set
 * the width with a CSS property in JavaScript.
 *
 * @param {Object} state The screen's state.
 * @returns {HTMLElement} The bar.
 */
export function progressBar(state) {
  const done = state.rows.filter(
    (row) => row.state === DONE || row.state === FAILED
  ).length;
  const fill = el('div', { class: 'progress-fill' });
  const share = state.total === 0 ? 0 : Math.round((done / state.total) * 100);

  fill.style.setProperty('--progress', `${share}%`);

  return el(
    'div',
    { class: 'progress' },
    el(
      'div',
      {
        class: 'progress-track',
        role: 'progressbar',
        'aria-valuenow': String(done),
        'aria-valuemin': '0',
        'aria-valuemax': String(state.total),
        'aria-label': 'Opportunities sent'
      },
      fill
    ),
    el('span', {
      class: 'progress-count mono muted micro',
      text: `${done} of ${counted(state.total, 'opportunity', 'opportunities')}`
    })
  );
}

/** Return one opportunity's row.
 *
 * A failed row shows the **job's** ID as its reference, because it is
 * in the service's log with the reason.
 *
 * @param {Object} row One opportunity's progress.
 * @param {string} jobId The job doing the send.
 * @param {Function} onCopy What copying the reference does.
 * @param {string} copied Which reference was just copied.
 * @returns {HTMLElement} The row.
 */
function sendRow(row, jobId, onCopy, copied) {
  const shown = STATES[row.state];
  const words = row.state === DONE
    ? `${counted(row.created, 'shift')} created`
    : shown.words;

  return el(
    'div',
    { class: `row-card send-row send-row-${row.state}` },
    icon(shown.glyph),
    el(
      'span',
      { class: 'send-row-main' },
      el('span', { class: 'send-row-title', text: row.title }),
      row.skipped === 0
        ? null
        : el('span', {
          class: 'muted note',
          text: `${row.skipped} already in Amplify, skipped`
        }),
      row.detail === ''
        ? null
        : el(
          'span',
          { class: 'send-row-error note' },
          el('span', { text: row.detail }),
          el(
            'button',
            {
              type: 'button',
              class: 'btn btn-ghost micro',
              onclick: () => onCopy(jobId)
            },
            icon('copy'),
            copied === jobId ? 'Copied' : jobId
          )
        )
    ),
    el('span', { class: 'send-row-status meta', text: words })
  );
}

/** Return what a retry has to say before it opens the confirmation.
 *
 * Shows that the preview is loading, that it failed, or that there is
 * nothing to send.
 *
 * @param {Object} state The screen's state.
 * @returns {Array<HTMLElement|null>} The messages, if any.
 */
function retryStatus(state) {
  return [
    state.reading
      ? el(
        'p',
        { class: 'sending-checking muted meta', role: 'status' },
        icon('circle-notch'),
        el('span', { text: RECHECKING })
      )
      : null,
    state.failure === null
      ? null
      : el(
        'p',
        { class: 'sending-failed meta', role: 'alert' },
        icon('warning-circle'),
        el(
          'span',
          { class: 'failed-words' },
          el('span', {
            text: `${RECHECK_FAILED} ${state.failure.detail}`
          }),
          state.failure.reference
            ? el(
              'span',
              { class: 'muted micro failure-reference' },
              'Reference ID ',
              el('span', { class: 'mono', text: state.failure.reference })
            )
            : null
        )
      ),
    state.notice === ''
      ? null
      : el(
        'p',
        { class: 'sending-notice meta', role: 'status' },
        icon('info'),
        el('span', { text: state.notice })
      )
  ];
}

/** Return the whole sending screen.
 *
 * @param {Object} state The screen's state.
 * @param {Object} handlers The event handlers.
 * @returns {HTMLElement} The screen.
 */
export function sendingScreen(state, handlers) {
  const failed = state.rows.filter((row) => row.state === FAILED).length;

  /* Show this only after the send stops, so that it cannot start twice. */
  const resumable = state.interrupted && !state.running;

  return el(
    'div',
    { class: 'sending' },
    el(
      'div',
      { class: 'sending-head' },
      el('h1', { class: 'screen-title', text: heading(state) }),
      el('span', {
        class: state.running || failed ? 'tag tag-alert' : 'tag tag-accent',
        text: statusText(state)
      })
    ),
    el('p', {
      class: 'muted meta sending-subline',
      text: state.running ? RUNNING : outcomeText(state)
    }),
    state.lost
      ? el(
        'p',
        { class: 'sending-lost meta', role: 'status' },
        icon('warning-circle'),
        el('span', { text: RECONNECTING })
      )
      : null,
    progressBar(state),
    el(
      'div',
      { class: 'send-rows' },
      state.rows.map(
        (row) => sendRow(row, state.jobId, handlers.onCopy, state.copied)
      )
    ),
    state.rows.length >= state.total
      ? null
      : el('p', {
        class: 'muted note sending-unreached',
        text: notReached(state.total - state.rows.length, state.total)
      }),
    retryStatus(state),
    el(
      'div',
      { class: 'sending-actions' },
      /* Use one button for both cases. An interrupted send does not
       * have any failed opportunities. */
      failed === 0 && !resumable
        ? null
        : el(
          'button',
          {
            type: 'button',
            class: 'btn btn-primary',
            /* Disable this only while the preview loads, so that it is
             * not loaded twice. */
            disabled: state.reading,
            onclick: handlers.onRetry
          },
          icon('arrows-clockwise'),
          resumable ? RESUME : `Retry the ${failed} that failed`
        ),
      el(
        'button',
        {
          type: 'button',
          class: 'btn btn-secondary',
          onclick: handlers.onBack
        },
        'Back to the run'
      ),
      state.running
        ? el('span', { class: 'muted meta', text: LEAVING_IS_SAFE })
        : null
    )
  );
}

export { WAITING, SENDING, DONE, FAILED, UNKNOWN };
