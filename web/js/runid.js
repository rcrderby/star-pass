/** The button that shows a run's ID.
 *
 * Used by the run picker and the runs list.
 *
 * Opens below the row, and not over the page like a 'Popover'.
 */

// Imports - Local
import { copyText } from './clipboard.js';
import { el, icon } from './dom.js';

/* The label for the run ID. CSS shows it in capital letters. */
const RUN_ID = 'Run ID';

/* The copy button's labels, before and after copying. */
const COPY = 'Copy';
const COPIED = 'Copied';

/* The labels of the buttons that show and hide the run ID. */
const OPEN = 'Show the run ID';
const CLOSE = 'Close';

/** Return the button that shows a run's ID, and the panel it opens.
 *
 * Returns the button and the panel separately, so that the panel can be
 * below the row.
 *
 * @param {Object} run A run from the API.
 * @param {string} named The run's name for screen readers.
 * @returns {Object} The 'info' button and its 'callout' panel.
 */
export function runIdCallout(run, named) {
  const copy = el(
    'button',
    {
      type: 'button',
      class: 'btn btn-ghost',
      onclick: async () => {
        const went = await copyText(run.id);

        copy.replaceChildren(
          icon(went ? 'check' : 'copy'),
          went ? COPIED : COPY
        );
      }
    },
    icon('copy'),
    COPY
  );

  const close = el(
    'button',
    {
      type: 'button',
      class: 'btn btn-icon btn-ghost run-id-close',
      'aria-label': CLOSE,
      title: CLOSE,
      onclick: () => show(false)
    },
    icon('x')
  );

  /* The ID, the copy button, and the close button, in that order. The
   * contents wrap if the row is too narrow. */
  const callout = el(
    'div',
    { class: 'run-id-callout', hidden: true },
    el('span', { class: 'muted run-id-label', text: RUN_ID }),
    el('span', { class: 'mono run-id-value', text: run.id }),
    copy,
    close
  );

  const info = el(
    'button',
    {
      type: 'button',
      class: 'btn btn-ghost btn-icon run-id-open',
      'aria-label': `${OPEN} for ${named}`,
      'aria-expanded': 'false',
      title: OPEN,
      onclick: () => show(callout.hidden)
    },
    icon('info')
  );

  /** Open or close the panel, from either button.
   *
   * Update 'aria-expanded' each time the panel opens or closes.
   *
   * @param {boolean} opening Whether to open the panel.
   * @returns {void}
   */
  function show(opening) {
    callout.hidden = !opening;
    info.setAttribute('aria-expanded', String(opening));

    if (!opening) {
      info.focus();
    }
  }

  return { info, callout };
}
