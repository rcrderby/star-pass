/* The steps of a collection and their progress.
 *
 * The calendar and Amplify have separate steps, because either can
 * fail. Steps are in the order that the core reports them.
 *
 * `phrases.json` has the text for each step.
 *
 * **A failed step does not have its own event.** If the job fails, the
 * active step is the one that failed.
 */

import { el, icon } from '../dom.js';
import { phrase } from '../phrases.js';

/* A collection's steps, in order. Sends use `read_opportunity`, so it
 * is not in this list. */
export const COLLECT_STEPS = [
  'read_calendar',
  'filter_events',
  'match_events',
  'read_opportunities',
  'store_events'
];

/* The states of a step. Every step starts as `pending`. */
export const PENDING = 'pending';
export const RUNNING = 'running';
export const DONE = 'done';
export const FAILED = 'failed';

/* The state of the active step when the job was interrupted. Do not use
 * `failed`, because the step did not report a failure. */
export const STOPPED = 'stopped';

/* The icon and text for each state. */
const STATES = {
  [PENDING]: { words: '', glyph: 'circle-dashed' },
  [RUNNING]: { words: 'Working', glyph: 'circle-notch' },
  [DONE]: { words: 'Done', glyph: 'check-circle' },
  [FAILED]: { words: 'Failed', glyph: 'warning-circle' },
  [STOPPED]: { words: 'Stopped', glyph: 'info' }
};

/** Return every step as pending.
 *
 * @returns {Array<Object>} One per step, in the order they happen.
 */
export function freshSteps() {
  return COLLECT_STEPS.map((step) => ({ step, state: PENDING }));
}

/** Return the list of steps.
 *
 * @param {Array<Object>} steps Each step and where it is.
 * @returns {HTMLElement} The list.
 */
export function stepList(steps) {
  return el(
    'div',
    { class: 'collect-steps' },
    steps.map(({ step, state }) => el(
      'div',
      { class: `row-card collect-step collect-step-${state}` },
      icon(STATES[state].glyph),
      el('span', {
        class: 'collect-step-words',
        text: phrase('step', step)
      }),
      el('span', {
        class: 'muted micro collect-step-state',
        text: STATES[state].words
      })
    ))
  );
}
