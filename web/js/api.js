/* Requests to the API.
 *
 * Requests use `/api` on the same origin. The frontend service adds the
 * API token. Never add it here.
 *
 * Writes include the `star_pass_csrf` cookie's value in the
 * `X-Star-Pass-CSRF` header. Some also require an `Idempotency-Key`.
 * Errors are problem documents (RFC 9457). An error with a status of
 * 500 or above has a reference and no reason.
 *
 * The frontend service forwards only the `accept`, `content-type`, and
 * `idempotency-key` headers.
 */

/* The API's path, on the same origin. */
const BASE = '/api/v1';

const CSRF_COOKIE = 'star_pass_csrf';
const CSRF_HEADER = 'X-Star-Pass-CSRF';
const IDEMPOTENCY_HEADER = 'Idempotency-Key';

const JSON_MEDIA_TYPE = 'application/json';
const PROBLEM_MEDIA_TYPE = 'application/problem+json';

/* Errors with this status or above do not include a reason. */
const OPAQUE_FROM = 500;

/* The status code for a rate limit. The response has a `Retry-After`
 * header. */
const TOO_OFTEN = 429;

/* The events in a job's stream. Browsers can only listen for events by
 * name, so list every event here. */
const STREAM_EVENTS = [
  'step_started',
  'step_finished',
  'step_failed',
  'sending_started',
  'opportunity_sent'
];

/* The last event in a stream, with the job's result. */
const JOB_FINISHED = 'job_finished';

/* The message when there is no response from the service. */
const UNREACHABLE = (
  'The web UI could not reach the service. It may be restarting. Try '
  + 'again in a moment.'
);

/* The message when an error is not a problem document, such as a
 * proxy's error page. */
const UNREADABLE = 'The web UI could not read the response.';

/**
 * A request that failed or was refused.
 *
 * Has the problem document's values. The reference identifies the
 * error in the service's log.
 */
export class ApiError extends Error {
  /**
   * @param {Object} fields The problem document's values.
   * @param {number} fields.status The status code, or 0 when there is
   *     no response.
   * @param {string} fields.detail The message, which is safe to show.
   * @param {string} [fields.title] A short summary of the problem type.
   * @param {string} [fields.reference] The error's reference.
   * @param {number} [fields.retryAfter] The number of seconds to wait.
   */
  constructor({ status, detail, title = '', reference = '', retryAfter = 0 }) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
    this.title = title;
    this.reference = reference;
    this.retryAfter = retryAfter;
  }

  /** Whether the error has a reference and no reason.
   *
   * @returns {boolean} Whether it has no reason.
   */
  get isOpaque() {
    return this.status >= OPAQUE_FROM;
  }

  /** Whether the caller exceeded a rate limit.
   *
   * Use `retryAfter` to show how long to wait.
   *
   * @returns {boolean} Whether the caller exceeded a rate limit.
   */
  get isTooOften() {
    return this.status === TOO_OFTEN;
  }
}

/** Return a cookie's value.
 *
 * Scripts cannot read the session cookie, which is HttpOnly. They can
 * read the CSRF cookie.
 *
 * @param {string} name The cookie's name.
 * @returns {string} The cookie's value, or an empty string.
 */
function cookie(name) {
  const wanted = `${name}=`;

  for (const entry of document.cookie.split(';')) {
    const trimmed = entry.trim();

    if (trimmed.startsWith(wanted)) {
      return decodeURIComponent(trimmed.slice(wanted.length));
    }
  }

  return '';
}

/** Return a new idempotency key.
 *
 * Use one key for each action, and reuse it only to retry that action.
 *
 * @returns {string} A new key.
 */
export function idempotencyKey() {
  return crypto.randomUUID();
}

/** Convert a failed response to an error.
 *
 * @param {Response} response The response.
 * @returns {Promise<ApiError>} The error.
 */
async function failure(response) {
  const retryAfter = Number(response.headers.get('retry-after')) || 0;
  const type = response.headers.get('content-type') || '';

  if (!type.startsWith(PROBLEM_MEDIA_TYPE)) {
    return new ApiError({
      status: response.status,
      detail: UNREADABLE,
      retryAfter
    });
  }

  let document_ = {};

  try {
    document_ = await response.json();
  } catch {
    return new ApiError({
      status: response.status,
      detail: UNREADABLE,
      retryAfter
    });
  }

  return new ApiError({
    status: response.status,
    detail: document_.detail || UNREADABLE,
    title: document_.title || '',
    reference: document_.reference || '',
    retryAfter
  });
}

/** Send a request to the API, and return the response.
 *
 * @param {string} path The path after `/api/v1`, which starts with a
 *     slash.
 * @param {Object} [options] The request's options.
 * @param {string} [options.method] The HTTP method. Defaults to GET.
 * @param {Object} [options.body] The request body, which is sent as
 *     JSON.
 * @param {string} [options.key] The `Idempotency-Key`, only for
 *     operations that require one.
 * @param {AbortSignal} [options.signal] Cancels the request.
 * @throws {ApiError} When the request fails or is refused.
 * @returns {Promise<Object|null>} The response, or null when it has no
 *     body.
 */
export async function ask(path, options = {}) {
  const { method = 'GET', body = null, key = '', signal = null } = options;
  const headers = { accept: `${JSON_MEDIA_TYPE}, ${PROBLEM_MEDIA_TYPE}` };

  if (body !== null) {
    headers['content-type'] = JSON_MEDIA_TYPE;
  }

  if (method !== 'GET' && method !== 'HEAD') {
    headers[CSRF_HEADER] = cookie(CSRF_COOKIE);
  }

  if (key) {
    headers[IDEMPOTENCY_HEADER] = key;
  }

  let response;

  try {
    response = await fetch(`${BASE}${path}`, {
      method,
      headers,
      signal,
      body: body === null ? null : JSON.stringify(body),
      /* Send the session cookie. */
      credentials: 'same-origin'
    });
  } catch (error) {
    if (error.name === 'AbortError') {
      throw error;
    }

    throw new ApiError({ status: 0, detail: UNREACHABLE });
  }

  if (!response.ok) {
    throw await failure(response);
  }

  if (response.status === 204 || response.status === 205) {
    return null;
  }

  return response.json();
}

/** Return all runs.
 *
 * @param {Object} [options] The request's options.
 * @returns {Promise<Array<Object>>} The runs.
 */
export function listRuns(options = {}) {
  return ask('/runs', options);
}

/** Return a run, with its events, opportunities, and change log.
 *
 * Returns all of the run's details in one response.
 *
 * @param {string} runId The run's ID.
 * @param {Object} [options] The request's options.
 * @returns {Promise<Object>} The run and its details.
 */
export function getRun(runId, options = {}) {
  return ask(`/runs/${encodeURIComponent(runId)}`, options);
}

/** Return a run's revisions, oldest to newest.
 *
 * @param {string} runId The run's ID.
 * @param {Object} [options] The request's options.
 * @returns {Promise<Array<Object>>} The revisions.
 */
export function listRevisions(runId, options = {}) {
  return ask(`/runs/${encodeURIComponent(runId)}/revisions`, options);
}

/** Save a run's current revision.
 *
 * Adds a copy of the revision to edit. Does not delete any revisions.
 *
 * Reuse the key only to retry the same save.
 *
 * @param {string} runId The run's ID.
 * @param {string} key The `Idempotency-Key` for this save.
 * @param {Object} [options] The request's options.
 * @returns {Promise<Object>} The new current revision.
 */
export function sealRevision(runId, key, options = {}) {
  return ask(`/runs/${encodeURIComponent(runId)}/revisions`, {
    ...options,
    method: 'POST',
    key
  });
}

/** Revert a run to an earlier revision.
 *
 * **Adds one revision**, and does not change the others. Returns the
 * full run.
 *
 * A key used for a different revision is refused.
 *
 * @param {string} runId The run's ID.
 * @param {number} number The number of the revision to copy.
 * @param {string} key The `Idempotency-Key` for this revert.
 * @param {Object} [options] The request's options.
 * @returns {Promise<Object>} The updated run.
 */
export function revertRevision(runId, number, key, options = {}) {
  const run = encodeURIComponent(runId);

  return ask(
    `/runs/${run}/revisions/${encodeURIComponent(number)}/revert`,
    { ...options, method: 'POST', key }
  );
}

/** Return the service's settings.
 *
 * Includes the categories for each calendar, which are not part of a
 * run.
 *
 * @param {Object} [options] The request's options.
 * @returns {Promise<Object>} The settings.
 */
export function getConfig(options = {}) {
  return ask('/config', options);
}

/** Return the service's version.
 *
 * Requires authentication, so that unauthenticated callers cannot see
 * which version is running.
 *
 * @param {Object} [options] The request's options.
 * @returns {Promise<Object>} The version.
 */
export function getVersion(options = {}) {
  return ask('/version', options);
}

/** Test the Amplify credential.
 *
 * **Do not add a request that changes a credential.**
 *
 * Returns the result and the credential's last four characters. A
 * refused credential is a result, and not an error.
 *
 * Each caller has a rate limit. Does not need an `Idempotency-Key`.
 *
 * @param {Object} [options] The request's options.
 * @returns {Promise<Object>} The result, and the credential's last four
 *     characters.
 */
export function testCredential(options = {}) {
  return ask('/credentials/test', { ...options, method: 'POST' });
}

/** Test the League Calendar key with each calendar.
 *
 * Has a separate rate limit from the Amplify test. `calendars` has the
 * result for each calendar.
 *
 * @param {Object} [options] The request's options.
 * @returns {Promise<Object>} The overall result, the key's last four
 *     characters, and each calendar's result.
 */
export function testCalendarCredential(options = {}) {
  return ask('/credentials/calendar/test', { ...options, method: 'POST' });
}

/** Edit a run's current revision.
 *
 * **Send one request for each action, and not for each event.** The
 * service applies all of a request or none of it.
 *
 * Use a new key for each action, because an edit can be repeated. Reuse
 * a key only to retry the same request. A different request with the
 * key is refused.
 *
 * @param {string} runId The run's ID.
 * @param {Array<Object>} operations The operations, in order.
 * @param {string} key The `Idempotency-Key` for this edit.
 * @param {Object} [options] The request's options.
 * @returns {Promise<Object>} The revision and its new change log
 *     entries.
 */
export function editEvents(runId, operations, key, options = {}) {
  return ask(`/runs/${encodeURIComponent(runId)}/events`, {
    ...options,
    method: 'PATCH',
    body: { operations },
    key
  });
}

/** Return the events in a run's date range that the run did not collect.
 *
 * Grouped by reason. Includes only reasons with events. Uses the stored
 * results of the collection.
 *
 * @param {string} runId The run's ID.
 * @param {Object} [options] The request's options.
 * @returns {Promise<Array<Object>>} A group for each reason.
 */
export function listUncollected(runId, options = {}) {
  return ask(`/runs/${encodeURIComponent(runId)}/uncollected`, options);
}

/** Return the shifts a run created in Amplify.
 *
 * The sent shifts are grouped by opportunity. The list is empty if the
 * run has not created any shifts.
 *
 * @param {string} runId The run's ID.
 * @param {Object} [options] The request's options.
 * @returns {Promise<Array<Object>>} A group for each opportunity.
 */
export function listSentShifts(runId, options = {}) {
  return ask(`/runs/${encodeURIComponent(runId)}/sent`, options);
}

/** Add an uncollected event to a run's current revision.
 *
 * **Does not need an `Idempotency-Key`**, because an event that is
 * already in the revision is refused.
 *
 * Use only events with `addable` set. Do not use the reason to decide
 * this.
 *
 * @param {string} runId The run's ID.
 * @param {string} uncollectedId The event's calendar ID.
 * @param {Object} [options] The request's options.
 * @returns {Promise<Object>} The revision and its new change log entry.
 */
export function addEvent(runId, uncollectedId, options = {}) {
  return ask(`/runs/${encodeURIComponent(runId)}/events`, {
    ...options,
    method: 'POST',
    body: { uncollectedId }
  });
}

/** Return the titles that the data model has not matched.
 *
 * These titles are not part of a run.
 *
 * @param {Object} [options] The request's options.
 * @returns {Promise<Array<Object>>} An entry for each title and
 *     calendar, newest first.
 */
export function listUnmatchedTitles(options = {}) {
  return ask('/unmatched-titles', options);
}

/** Record a sighting of an unmatched title.
 *
 * Requires the calendar, because each calendar has its own categories.
 * The run is optional.
 *
 * Does not need a key, because a run records each title once.
 *
 * @param {string} calendar The calendar's key.
 * @param {string} title The title, exactly as it is in the League
 *     Calendar.
 * @param {string} runId The ID of the run with the title.
 * @param {Object} [options] The request's options.
 * @returns {Promise<Object>} The updated entry.
 */
export function recordUnmatchedTitle(calendar, title, runId, options = {}) {
  return ask('/unmatched-titles', {
    ...options,
    method: 'POST',
    body: { calendar, title, runId }
  });
}

/** Collect a date range's events into a new run.
 *
 * Returns a job before the collection finishes.
 *
 * **Does not use an `Idempotency-Key`.** A repeated request creates
 * another run, so do not send a second one while the first is active.
 *
 * The date range's `end` is the day **after** its last day.
 *
 * @param {string} calendar The key of the calendar to collect.
 * @param {Object} window The date range.
 * @param {string} window.start The first day, as an ISO date.
 * @param {string} window.end The day after the last day, as an ISO
 *     date.
 * @param {Object} [options] The request's options.
 * @returns {Promise<Object>} The collection job.
 */
export function collectRun(calendar, window, options = {}) {
  return ask('/runs', {
    ...options,
    method: 'POST',
    body: { calendar, window }
  });
}

/** Collect a run again, and replace its events.
 *
 * `expectedChangeCount` is the number of changes the user confirmed.
 * The request is refused if the count is different.
 *
 * Does not use an `Idempotency-Key`.
 *
 * @param {string} runId The ID of the run to collect again.
 * @param {number} expectedChangeCount The number of changes the user
 *     saw.
 * @param {Object} [options] The request's options.
 * @returns {Promise<Object>} The collection job.
 */
export function recollectRun(runId, expectedChangeCount, options = {}) {
  return ask(`/runs/${encodeURIComponent(runId)}/recollect`, {
    ...options,
    method: 'POST',
    body: { expectedChangeCount }
  });
}

/** Delete a run and its records.
 *
 * Use `mayDelete` to check whether a run can be deleted. A run that
 * sent shifts, or has an active job, is refused.
 *
 * The response has no body.
 *
 * @param {string} runId The run's ID.
 * @param {Object} [options] The request's options.
 * @returns {Promise<null>} Resolves after the run is deleted.
 */
export function deleteRun(runId, options = {}) {
  return ask(`/runs/${encodeURIComponent(runId)}`, {
    ...options,
    method: 'DELETE'
  });
}

/** Return a preview of sending the run's current revision.
 *
 * **This checks Amplify for existing shifts.** The totals do not
 * include them, and `skipped` lists them.
 *
 * @param {string} runId The run's ID.
 * @param {Object} [options] The request's options.
 * @returns {Promise<Object>} The preview.
 */
export function getPreview(runId, options = {}) {
  return ask(`/runs/${encodeURIComponent(runId)}/preview`, options);
}

/** Send a run's shifts to Amplify.
 *
 * Returns a job before the send finishes.
 *
 * `expectedShiftCount` is the preview's `totals.willCreate`, which the
 * user confirmed. The request is refused if the count is different.
 *
 * @param {string} runId The run's ID.
 * @param {number} expectedShiftCount The number of shifts the user saw.
 * @param {string} key The `Idempotency-Key` for this send.
 * @param {Object} [options] The request's options.
 * @returns {Promise<Object>} The send job.
 */
export function sendRun(runId, expectedShiftCount, key, options = {}) {
  return ask(`/runs/${encodeURIComponent(runId)}/send`, {
    ...options,
    method: 'POST',
    body: { expectedShiftCount },
    key
  });
}

/** Return a job's progress.
 *
 * Use this for a job that started before the page loaded.
 *
 * @param {string} jobId The job's ID.
 * @param {Object} [options] The request's options.
 * @returns {Promise<Object>} The job.
 */
export function getJob(jobId, options = {}) {
  return ask(`/jobs/${encodeURIComponent(jobId)}`, options);
}

/** Resume an interrupted job.
 *
 * Never resume a job automatically. A resumed send reads each
 * opportunity and creates only its missing shifts. The job keeps its ID
 * and events, so its stream can have more than one `sending_started`
 * event.
 *
 * **Does not use an `Idempotency-Key`**, because only an interrupted
 * job can be resumed.
 *
 * @param {string} jobId The ID of the job to resume.
 * @param {Object} [options] The request's options.
 * @returns {Promise<Object>} The job, which is queued again.
 */
export function resumeJob(jobId, options = {}) {
  return ask(`/jobs/${encodeURIComponent(jobId)}/resume`, {
    ...options,
    method: 'POST'
  });
}

/** Follow a job's events until it ends.
 *
 * Uses an `EventSource`.
 *
 * **The page can reconnect to a stream.** A new stream starts with the
 * job's first event. To continue a stream, the browser sends
 * `Last-Event-ID`.
 *
 * Close the stream after its last event. Otherwise, the browser
 * reconnects to it.
 *
 * @param {string} jobId The job's ID.
 * @param {Object} handlers The event handlers.
 * @param {Function} handlers.onEvent Called with each event's name and
 *     data.
 * @param {Function} handlers.onFinished Called with the job's ID,
 *     status, and detail from the last event.
 * @param {Function} handlers.onLost Called when the connection is lost
 *     and the browser is reconnecting.
 * @returns {EventSource} The stream, which the caller can close.
 */
export function followJob(jobId, handlers) {
  const source = new EventSource(
    `${BASE}/jobs/${encodeURIComponent(jobId)}/events`
  );

  for (const kind of STREAM_EVENTS) {
    source.addEventListener(kind, (frame) => {
      handlers.onEvent(kind, JSON.parse(frame.data));
    });
  }

  source.addEventListener(JOB_FINISHED, (frame) => {
    source.close();
    handlers.onFinished(JSON.parse(frame.data));
  });

  source.addEventListener('error', () => {
    /* The browser reconnects automatically. Do not treat a lost
     * connection as the end of the job. */
    if (source.readyState !== EventSource.CLOSED) {
      handlers.onLost();
    }
  });

  return source;
}
