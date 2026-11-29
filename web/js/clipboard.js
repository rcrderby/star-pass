/* Copies text to the clipboard.
 *
 * If the browser refuses, the text is still on the screen, so do not
 * show an error.
 */

/** Put text on the clipboard, and say whether it went.
 *
 * Browsers can refuse access to the clipboard. Returns false and does
 * not raise an error.
 *
 * @param {string} text What to copy.
 * @returns {Promise<boolean>} Whether the text was copied.
 */
export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);

    return true;
  } catch (error) {
    console.error(error);

    return false;
  }
}
