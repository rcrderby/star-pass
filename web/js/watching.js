/* How a screen follows a job.
 *
 * Used by the collection and send screens. A new stream includes all of
 * the job's events, so a screen can show a job that it did not start.
 *
 * A lost connection does not mean that the job failed.
 */

import { followJob } from './api.js';

/** Send a job's events to a screen.
 *
 * @param {Object} job The job, as the service reports it.
 * @param {Object} screen The screen, with three methods:
 *     `reported(kind, payload)` for each event, `finished(ending)` for
 *     the last event, and `lost()` when the browser is reconnecting. Do
 *     not show a lost connection as a failed job.
 * @returns {EventSource} The stream, which the screen can close.
 */
export function watchJob(job, screen) {
  return followJob(job.id, {
    onEvent: (kind, payload) => screen.reported(kind, payload),
    onFinished: (ending) => screen.finished(ending),
    onLost: () => screen.lost()
  });
}
