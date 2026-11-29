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
 * @param {string} when An ISO 8601 UTC time.
 * @param {string} timeZone The run's time zone.
 * @throws {Error} When there is no time zone.
 * @returns {string} The date and time, in that time zone.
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

/** Return a date for a heading.
 *
 * A run's dates have no time zone. Use UTC to create and format them.
 * `new Date('2026-08-12')` is midnight in UTC, which is the day before
 * in some time zones.
 *
 * @param {string} day The ISO date.
 * @returns {string} The weekday, month, day, and year.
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

/** Return a short date for a date range.
 *
 * @param {string} day The ISO date.
 * @param {boolean} [withYear] Whether to include the year.
 * @returns {string} The date, such as `Aug 1` or `Sep 7 2026`.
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

/** Format a run's date range.
 *
 * Uses `start` and `lastDay`. Do not show `end`, which is the day after
 * the last day.
 *
 * @param {Object} window The run's date range.
 * @returns {string} The date range, such as `Aug 1 to Sep 7 2026`.
 */
export function windowText(window) {
  return `${shortDay(window.start)} to ${shortDay(window.lastDay, true)}`;
}

/** Return a number and its noun, such as `1 shift`.
 *
 * Use this for every count.
 *
 * @param {number} count The number.
 * @param {string} noun The singular noun.
 * @param {string} [plural] The plural. Defaults to the noun and an `s`.
 * @returns {string} The text, such as `1 shift` or `3 opportunities`.
 */
export function counted(count, noun, plural = null) {
  const many = plural === null ? `${noun}s` : plural;

  return `${count} ${count === 1 ? noun : many}`;
}

/** Return the text for a length in minutes.
 *
 * @param {number} minutes The shift's length.
 * @returns {string} The text, such as `60 min`.
 */
export function lengthText(minutes) {
  return `${minutes} min`;
}

/** Return today's date in the configured time zone.
 *
 * **Use this function to get the current date.** It uses the time zone
 * from the API.
 *
 * `en-CA` formats a short date as an ISO date.
 *
 * @param {string} timeZone The configured time zone.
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
 * Use this to create a date range's **exclusive** end. Use the API's
 * `lastDay` to show its last day.
 *
 * Uses UTC, because `new Date('2026-09-30')` can be a different day in
 * other time zones.
 *
 * @param {string} day The ISO date.
 * @returns {string} The next day, as an ISO date.
 */
export function dayAfter(day) {
  const [year, month, date] = day.split('-').map(Number);
  const next = new Date(Date.UTC(year, month - 1, date + 1));

  return next.toISOString().slice(0, 10);
}

/** Return the number of days in a date range, including the last day.
 *
 * @param {string} first The first day, as an ISO date.
 * @param {string} last The last day, as an ISO date.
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

/** Return the first and last days of a month.
 *
 * Uses the current date in the time zone from the API.
 *
 * @param {string} timeZone The configured time zone.
 * @param {number} monthsAhead 0 for this month, or 1 for the next
 *     month.
 * @returns {Object} The `first` and `last` days, as ISO dates.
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

/** Return a date with the full name of its month.
 *
 * @param {string} day The ISO date.
 * @returns {string} The date, such as `September 1, 2026`.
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
