/* The message for a refused request.
 *
 * Shows the message above the content, which did not change.
 *
 * **Always show the service's reason.** Do not write a different one.
 */

import { el, icon } from './dom.js';

/* Use the alert color only for errors. */
const ALERT = 'banner banner-alert';

/** Return the message for a refused request.
 *
 * @param {Object} options The error's details.
 * @param {string} options.said The action that failed, as a sentence.
 * @param {ApiError} options.failure The error.
 * @returns {HTMLElement} The message.
 */
export function refusalNotice({ said, failure }) {
  return el(
    'div',
    { class: ALERT, role: 'alert' },
    icon('warning-circle'),
    el(
      'span',
      { class: 'banner-words meta' },
      el('span', { text: `${said} ${failure.detail}` }),
      failure.reference
        ? el(
          'span',
          { class: 'muted micro failure-reference' },
          'Reference ID ',
          el('span', { class: 'mono', text: failure.reference })
        )
        : null
    )
  );
}
