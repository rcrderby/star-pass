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

/** Return a run's name, which is its calendar and date range.
 *
 * @param {Object} run A run from the API.
 * @returns {string} The name.
 */
export function runLabel(run) {
  return `${run.calendar} · ${windowText(run.window)}`;
}

/** Return a run's status label.
 *
 * A run that sent shifts has a filled tag. Other runs have an outlined
 * tag.
 *
 * @param {Object} run A run from the API.
 * @returns {HTMLElement} The label.
 */
export function runStatusTag(run) {
  return el('span', {
    class: run.sentAt ? 'tag tag-neutral' : 'tag tag-outline',
    text: phrase('runStatus', run.status)
  });
}

/** Return when a run was collected, in its time zone.
 *
 * Uses the date range's time zone, and not the browser's.
 *
 * @param {Object} run A run from the API.
 * @returns {string} The time.
 */
export function collectedAt(run) {
  return moment(run.collectedAt, run.window.timezone);
}
