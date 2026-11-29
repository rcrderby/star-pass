/* Formats values from the API.
 *
 * **Always use the time zone from the API**, such as a run's. Never use
 * the browser's time zone, because it can show the wrong day.
 */

/* The error for a missing time zone. Formatters would use the browser's
 * time zone instead. */
const MISSING_ZONE = 'A time cannot be shown without the zone it belongs to.';

/* The number of milliseconds in a day, for UTC dates. */
const MILLISECONDS_PER_DAY = 86400000;

/** Format a timestamp.
 *
 * @param {string} when ISO-8601 UTC, as the repository records it.
 * @param {string} timeZone The run's zone, from its window.
 * @throws {Error} When there is no time zone.
 * @returns {string} The day and time, in that zone.
 */
export function moment(when, timeZone) {
  if (!timeZone) {
    throw new Error(MISSING_ZONE);
  }

  const shown = new Intl.DateTimeFormat('en-US', {
    timeZone,
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit'
  }).format(new Date(when));

  /* The design uses lowercase 'am' and 'pm'. */
  return shown.replace(' AM', ' am').replace(' PM', ' pm');
}

/** Return a bare calendar day as a heading names it.
 *
 * A run's dates have no time zone. Use UTC to create and format them.
 * `new Date('2026-08-12')` is midnight in UTC, which is the day before
 * in some time zones.
 *
 * @param {string} day An ISO date, as the run stores it.
 * @returns {string} The weekday, month, day and year.
 */
export function dayHeading(day) {
  const [year, month, date] = day.split('-').map(Number);

  return new Intl.DateTimeFormat('en-US', {
    timeZone: 'UTC',
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric'
  }).format(new Date(Date.UTC(year, month - 1, date)));
}

/** Return a bare calendar day, short, for a window.
 *
 * @param {string} day An ISO date.
 * @param {boolean} [withYear] Whether to name the year.
 * @returns {string} Such as `Aug 1`, or `Sep 7 2026`.
 */
export function shortDay(day, withYear = false) {
  const [year, month, date] = day.split('-').map(Number);
  const shown = new Intl.DateTimeFormat('en-US', {
    timeZone: 'UTC',
    month: 'short',
    day: 'numeric'
  }).format(new Date(Date.UTC(year, month - 1, date)));

  return withYear ? `${shown} ${year}` : shown;
}

/** Format a run's window.
 *
 * Uses `start` and `lastDay`. Do not show `end`, which is the day after
 * the last day.
 *
 * @param {Object} window A run's window.
 * @returns {string} Such as `Aug 1 to Sep 7 2026`.
 */
export function windowText(window) {
  return `${shortDay(window.start)} to ${shortDay(window.lastDay, true)}`;
}

/** Return a count with its noun, singular where it should be.
 *
 * Use this for every count.
 *
 * @param {number} count How many.
 * @param {string} noun What of, singular.
 * @param {string} [plural] The plural. Defaults to the noun and an `s`.
 * @returns {string} Such as `1 shift` or `3 opportunities`.
 */
export function counted(count, noun, plural = null) {
  const many = plural === null ? `${noun}s` : plural;

  return `${count} ${count === 1 ? noun : many}`;
}

/** Return a length in minutes as the table shows it.
 *
 * @param {number} minutes How long the shift lasts.
 * @returns {string} Such as `60 min`.
 */
export function lengthText(minutes) {
  return `${minutes} min`;
}

/** Return today's date, as the server's zone has it.
 *
 * **Use this function to get the current date.** It uses the time zone
 * from the API.
 *
 * `en-CA` formats a short date as an ISO date.
 *
 * @param {string} timeZone The zone `GET /config` reports.
 * @throws {Error} When there is no time zone.
 * @returns {string} The current date in that time zone, as an ISO date.
 */
export function today(timeZone) {
  if (!timeZone) {
    throw new Error(MISSING_ZONE);
  }

  return new Intl.DateTimeFormat('en-CA', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit'
  }).format(new Date());
}

/** Return the day after a date.
 *
 * Use this to create a window's **exclusive** end. Use the API's
 * `lastDay` to show its last day.
 *
 * Uses UTC, because `new Date('2026-09-30')` can be a different day in
 * other time zones.
 *
 * @param {string} day An ISO date.
 * @returns {string} The next one.
 */
export function dayAfter(day) {
  const [year, month, date] = day.split('-').map(Number);
  const next = new Date(Date.UTC(year, month - 1, date + 1));

  return next.toISOString().slice(0, 10);
}

/** Return how many days a window covers, counting its last day.
 *
 * @param {string} first The first day, as an ISO date.
 * @param {string} last The last day it covers.
 * @returns {number} The number of days, which is not above 0 when the
 *     last day is before the first day.
 */
export function spanDays(first, last) {
  const [fromYear, fromMonth, fromDate] = first.split('-').map(Number);
  const [toYear, toMonth, toDate] = last.split('-').map(Number);
  const from = Date.UTC(fromYear, fromMonth - 1, fromDate);
  const to = Date.UTC(toYear, toMonth - 1, toDate);

  return Math.round((to - from) / MILLISECONDS_PER_DAY) + 1;
}

/** Return a month's window, as a first day and a last day.
 *
 * Uses the current date in the time zone from the API.
 *
 * @param {string} timeZone The zone `GET /config` reports.
 * @param {number} monthsAhead 0 for this month, 1 for the next.
 * @returns {Object} Its `first` and `last` day, as ISO dates.
 */
export function monthWindow(timeZone, monthsAhead) {
  const [year, month] = today(timeZone).split('-').map(Number);
  const first = new Date(Date.UTC(year, month - 1 + monthsAhead, 1));
  const last = new Date(Date.UTC(year, month + monthsAhead, 0));

  return {
    first: first.toISOString().slice(0, 10),
    last: last.toISOString().slice(0, 10)
  };
}

/** Return a bare calendar day, spelled out.
 *
 * @param {string} day An ISO date.
 * @returns {string} Such as `September 1, 2026`.
 */
export function longDay(day) {
  const [year, month, date] = day.split('-').map(Number);

  return new Intl.DateTimeFormat('en-US', {
    timeZone: 'UTC',
    year: 'numeric',
    month: 'long',
    day: 'numeric'
  }).format(new Date(Date.UTC(year, month - 1, date)));
}
