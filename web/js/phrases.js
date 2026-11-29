/* The text for the API's values.
 *
 * Converts values from the API, such as `partly_sent`, to text. The
 * command line has its own text.
 *
 * The text is in `phrases.json`. `tests/test_web_phrases.py` checks
 * that every value has text.
 *
 * The text is loaded once, before any screen is shown.
 */

const PHRASES_URL = '/phrases.json';

let loaded = null;

/** Read the text once.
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

/** Return the text for an ID.
 *
 * @param {string} group The group to read, such as `runStatus`.
 * @param {string} key The ID from the API.
 * @returns {string} The text, or the value if it has no text.
 */
export function phrase(group, key) {
  return loaded?.[group]?.[key] ?? key;
}

/** Return text with values in its placeholders.
 *
 * Replaces each `{name}` in the text with its value.
 *
 * @param {string} group The group to read.
 * @param {string} key The ID from the API.
 * @param {Object} values The values for the placeholders.
 * @returns {string} The text.
 */
export function filled(group, key, values) {
  return phrase(group, key).replace(
    /\{(\w+)\}/g,
    (whole, name) => (name in values ? String(values[name]) : whole)
  );
}
