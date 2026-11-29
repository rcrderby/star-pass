/* The banners above the table.
 *
 * Banners are in a fixed order, and each is shown only when it applies.
 * Some can filter the table.
 */

import { el, icon } from '../dom.js';
import { counted } from '../format.js';

/* The banner styles. Use the alert color only for problems that stop a
 * send. */
const ACCENT = 'banner banner-accent';
const SECONDARY = 'banner banner-secondary';
const NOTICE = 'banner banner-notice';
const ALERT = 'banner banner-alert';

/* The statuses with their own banners. The first two are for runs that
 * sent shifts. The table also uses 'RUN_FAILED'. */
const PARTLY_SENT = 'partly_sent';
const SENT = 'sent';
export const RUN_FAILED = 'failed';

/* The events that each filter selects.
 *
 * **Use these functions for both the counts in the banners and the rows
 * in the table**, so that they match. */
export const FILTER_SELECTS = {
  blocking: (event) => event.blocking,
  fuzzy: (event) => event.match !== null && event.match.kind === 'fuzzy',
  repeated: (event) => event.duplicateOf !== null
};

/** Return one banner.
 *
 * @param {Object} options The banner's content and style.
 * @param {string} options.tone The banner's class.
 * @param {string} options.glyph Icon beside the words.
 * @param {string} options.words The banner's text.
 * @param {HTMLElement} [options.action] A control at its right.
 * @returns {HTMLElement} The banner.
 */
function banner({ tone, glyph, words, action = null }) {
  return el(
    'div',
    { class: tone },
    icon(glyph),
    el('span', { class: 'banner-words meta', text: words }),
    action
  );
}

/** Return the toggle that narrows the table to what a banner counted.
 *
 * @param {boolean} on Whether the filter is on.
 * @param {Function} onToggle What pressing it does.
 * @returns {HTMLElement} The toggle.
 */
function showOnlyThese(on, onToggle) {
  return el(
    'button',
    {
      type: 'button',
      class: on ? 'btn btn-primary' : 'btn btn-secondary',
      'aria-pressed': String(on),
      onclick: onToggle
    },
    icon('funnel'),
    on ? 'Showing only these' : 'Show only these',

    /* Show an icon to turn off the filter. */
    on ? icon('x') : null
  );
}

/** Return the control that opens the job a run was left with.
 *
 * @param {Function} onSee What pressing it does.
 * @returns {HTMLElement} The control.
 */
function seeWhatHappened(onSee) {
  return el(
    'button',
    { type: 'button', class: 'btn btn-primary', onclick: onSee },
    icon('arrow-right'),
    'See what happened'
  );
}

/** Return the control that opens the Sent tab.
 *
 * @param {Function} onSee What pressing it does.
 * @returns {HTMLElement} The control.
 */
function seeWhatWasSent(onSee) {
  return el(
    'button',
    { type: 'button', class: 'btn btn-secondary', onclick: onSee },
    icon('arrow-right'),
    'See what was sent'
  );
}

/** Return the run's banners, in order.
 *
 * @param {Object} state The screen's state.
 * @param {Object} handlers What the filters do.
 * @param {Function} handlers.onSeeInterrupted Opens the interrupted
 *     job.
 * @param {Function} handlers.onSeeSent Open the Sent tab.
 * @returns {Array<HTMLElement>} The banners.
 */
export function reviewBanners(state, handlers) {
  const { run, events, filters } = state;
  const blocking = events.filter(FILTER_SELECTS.blocking);
  const fuzzy = events.filter(FILTER_SELECTS.fuzzy);
  const repeated = events.filter(FILTER_SELECTS.repeated);
  const banners = [];

  /* Show this banner first, in the alert color. Some of the job's
   * shifts may already be in Amplify.
   *
   * Use a banner, and do not open the job automatically. Otherwise, the
   * user could not go back to the run. */
  if (run.interruptedJobId !== null) {
    banners.push(banner({
      tone: ALERT,
      glyph: 'warning-circle',
      words: 'The service stopped while this run had work in hand. '
        + 'What it had done by then is worth looking at before '
        + 'anything else is asked of the run.',
      action: seeWhatHappened(handlers.onSeeInterrupted)
    }));
  }

  /* The collection failed, so the run has no events. The user can
   * collect the events again or delete the run. */
  if (run.status === RUN_FAILED) {
    banners.push(banner({
      tone: ALERT,
      glyph: 'warning-circle',
      words: 'This run has no events because its collection stopped '
        + 'early. Try collecting events from the same date range again.'
    }));
  }

  /* Use the status, and not `sent_at`, which is set for both sent and
   * partly sent runs. */
  if (run.status === PARTLY_SENT) {
    banners.push(banner({
      tone: ACCENT,
      glyph: 'circle-half-tilt',
      words: 'Some shifts in this run reached Amplify before the send '
        + 'stopped. The run can\'t be changed. Finishing the send '
        + 'creates only the missing shifts.',
      action: seeWhatWasSent(handlers.onSeeSent)
    }));
  }

  if (run.status === SENT) {
    banners.push(banner({
      tone: ACCENT,
      glyph: 'check-circle',
      words: 'This run was sent to Amplify and can\'t be changed. To '
        + 'correct something, start a new run.',
      action: seeWhatWasSent(handlers.onSeeSent)
    }));
  }

  if (repeated.length > 0) {
    banners.push(banner({
      tone: NOTICE,
      glyph: 'copy',
      words: `${counted(repeated.length, 'repeated row')} will not create `
        + `${repeated.length === 1 ? 'a new shift' : 'new shifts'}.`,
      action: showOnlyThese(filters.repeated, handlers.onToggleRepeated)
    }));
  }

  if (blocking.length > 0) {
    banners.push(banner({
      tone: ALERT,
      glyph: 'warning-circle',
      words: `${blocking.length} event`
        + `${blocking.length === 1 ? ' has' : 's have'} no opportunity. `
        + 'You may not send this run until each event has a matching '
        + 'opportunity.',
      action: showOnlyThese(filters.blocking, handlers.onToggleBlocking)
    }));
  }

  if (fuzzy.length > 0) {
    banners.push(banner({
      tone: SECONDARY,
      glyph: 'magic-wand',
      words: `${fuzzy.length} event`
        + `${fuzzy.length === 1 ? ' was' : 's were'} matched by `
        + 'similarity, not by a keyword',
      action: showOnlyThese(filters.fuzzy, handlers.onToggleFuzzy)
    }));
  }

  return banners;
}
