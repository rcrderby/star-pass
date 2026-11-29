/* What is worth saying about the whole run before the table says it
 * row by row.
 *
 * Stacked in a fixed order, and each is absent when it has nothing to
 * report -- a banner reading "0 events" is a banner nobody needs.
 * Two of them carry a filter, because the useful next move after
 * being told four events want a look is to see only those four.
 */

import { el, icon } from '../dom.js';
import { counted } from '../format.js';

/* What each banner is drawn in. The alert one is the only thing on
 * this screen allowed the alert colour, which is what makes it read
 * as the one thing stopping the send. */
const ACCENT = 'banner banner-accent';
const SECONDARY = 'banner banner-secondary';
const NOTICE = 'banner banner-notice';
const ALERT = 'banner banner-alert';

/* Statuses the run publishes that each get their own banner. The
 * first two mean shifts reached Amplify. 'RUN_FAILED' is exported
 * because the table's empty line keys on it too: a run whose
 * collection failed is accounted for here, and saying it a second
 * time down there in different words reads as two problems. */
const PARTLY_SENT = 'partly_sent';
const SENT = 'sent';
export const RUN_FAILED = 'failed';

/* What each filter selects, keyed by the name the screen holds it
 * under.
 *
 * **Stated once, and read by both sides.** A banner counts the rows a
 * filter would leave, and the filter hides the rows it would not, so
 * the two are the same fact in opposite polarity -- and they were
 * written out separately, here and in the screen's own 'showing'.
 * That is what let a filter go on hiding rows after its banner had
 * stopped being drawn: nothing tied the count that decides whether
 * the control exists to the test that decides what is shown. */
export const FILTER_SELECTS = {
  blocking: (event) => event.blocking,
  fuzzy: (event) => event.match !== null && event.match.kind === 'fuzzy',
  repeated: (event) => event.duplicateOf !== null
};

/** Return one banner.
 *
 * @param {Object} options What it says and how it looks.
 * @param {string} options.tone Which class it carries.
 * @param {string} options.glyph Icon beside the words.
 * @param {string} options.words What it says.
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
 * @param {boolean} on Whether it is showing only those.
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

    /* A cross on the trailing edge once the filter is on, because
     * this control is the only way back out and "Showing only these"
     * does not say that pressing it stops. The funnel stays: what the
     * control is about does not change when it is pressed. */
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

/** Return the banners this run wants, in order.
 *
 * @param {Object} state What the screen is showing.
 * @param {Object} handlers What the filters do.
 * @param {Function} handlers.onSeeInterrupted Open the job the
 *     service stopped in the middle of.
 * @param {Function} handlers.onSeeSent Open the Sent tab.
 * @returns {Array<HTMLElement>} The banners.
 */
export function reviewBanners(state, handlers) {
  const { run, events, filters } = state;
  const blocking = events.filter(FILTER_SELECTS.blocking);
  const fuzzy = events.filter(FILTER_SELECTS.fuzzy);
  const repeated = events.filter(FILTER_SELECTS.repeated);
  const banners = [];

  /* First, and in the alert colour, because it is the one thing here
   * that is not a fact about the run but a question left open about
   * it: a write to Amplify stopped in the middle, and how far it got
   * is not something this service knows.
   *
   * A banner rather than a screen of its own to open on. An
   * interrupted job stays interrupted until somebody acts on it, so a
   * run that opened on it would be a run whose "Back to the run"
   * came straight back -- unlike a job still running, which finishes
   * and stops being the run's. */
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

  /* A run whose first collection failed holds no revision, so the
   * table below is empty and says so in the words of a search that
   * found nothing.  Without this the screen gives no account of
   * itself at all: the status is drawn in the run picker and nowhere
   * on the run.  What such a run wants is to be collected again, or
   * deleted. */
  if (run.status === RUN_FAILED) {
    banners.push(banner({
      tone: ALERT,
      glyph: 'warning-circle',
      words: 'This run has no events because its collection stopped '
        + 'early. Try collecting events from the same date range again.'
    }));
  }

  /* Keyed on the status and not on `sent_at`, which `mark_sent`
   * writes for both of the statuses that mean shifts reached Amplify.
   * A partly sent run told "The run was sent to Amplify" is a run
   * contradicting the tag one line above it, and the two states are
   * not the same news: one is a run that is done, the other a run
   * with work still in it. */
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
