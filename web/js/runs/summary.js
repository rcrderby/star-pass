/* A run's label and status.
 *
 * The runs list and the run picker use these functions, so that they
 * show runs in the same way.
 *
 * The API returns the status, and `phrases.json` has its text.
 */

import { el } from '../dom.js';
import { moment, windowText } from '../format.js';
import { phrase } from '../phrases.js';

/** Return what a run is called: its calendar and its window.
 *
 * @param {Object} run A run from the API.
 * @returns {string} The label.
 */
export function runLabel(run) {
  return `${run.calendar} · ${windowText(run.window)}`;
}

/** Return the tag saying where a run is.
 *
 * A run that sent shifts has a filled tag. Other runs have an outlined
 * tag.
 *
 * @param {Object} run A run from the API.
 * @returns {HTMLElement} The tag.
 */
export function runStatusTag(run) {
  return el('span', {
    class: run.sentAt ? 'tag tag-neutral' : 'tag tag-outline',
    text: phrase('runStatus', run.status)
  });
}

/** Return when a run was collected, in its own window's zone.
 *
 * Uses the window's time zone, and not the browser's.
 *
 * @param {Object} run A run from the API.
 * @returns {string} The time.
 */
export function collectedAt(run) {
  return moment(run.collectedAt, run.window.timezone);
}
