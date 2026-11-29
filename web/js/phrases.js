/* The words this page puts on the identifiers the contract publishes.
 *
 * Converts identifiers from the API, such as `partly_sent`, to text.
 * The command line has its own text.
 *
 * The text is in `phrases.json`. `tests/test_web_phrases.py` checks
 * that every identifier has text.
 *
 * The text is loaded once, before any screen is shown.
 */

const PHRASES_URL = '/phrases.json';

let loaded = null;

/** Read the wordings, once.
 *
 * @throws {Error} When the file cannot be read. Do not show screens
 *     without their text.
 * @returns {Promise<void>} Resolves when the text is loaded.
 */
export async function loadPhrases() {
  const response = await fetch(PHRASES_URL, { credentials: 'same-origin' });

  if (!response.ok) {
    throw new Error(`${PHRASES_URL} could not be read.`);
  }

  loaded = await response.json();
}

/** Return what to call one identifier.
 *
 * @param {string} group Which map to read, such as `runStatus`.
 * @param {string} key The identifier the contract published.
 * @returns {string} The text, or the identifier if it has no text.
 */
export function phrase(group, key) {
  return loaded?.[group]?.[key] ?? key;
}

/** Return a wording with its placeholders filled in.
 *
 * Replaces each `{name}` in the text with its value.
 *
 * @param {string} group Which map to read.
 * @param {string} key The identifier the contract published.
 * @param {Object} values What to put in the gaps.
 * @returns {string} The sentence.
 */
export function filled(group, key, values) {
  return phrase(group, key).replace(
    /\{(\w+)\}/g,
    (whole, name) => (name in values ? String(values[name]) : whole)
  );
}
