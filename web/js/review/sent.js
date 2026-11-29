/* The Sent tab: the shifts a run created in Amplify.
 *
 * Read-only. Uses the run's sent shifts, and not its events.
 */

import { el, icon } from '../dom.js';
import { counted, lengthText, moment, shortDay } from '../format.js';

/* The text above the shifts. */
const LEDE = (
  'The shifts this run created in Amplify. Shifts that were already '
  + 'in Amplify are not included.'
);

/* The message when the run created no shifts. */
const NOTHING_SENT = (
  'This run did not create any shifts, because all of its shifts were '
  + 'already in Amplify.'
);

/* The text for a shift with no recorded volunteer slots. */
const SLOTS_UNKNOWN = 'volunteer slots not recorded';

/** Return a sent shift's row.
 *
 * @param {Object} shift The sent shift from the API.
 * @param {string} timeZone The run's time zone.
 * @returns {HTMLElement} The row.
 */
function sentRow(shift, timeZone) {
  return el(
    'div',
    { class: 'row-card uncollected-row sent-row' },
    el('span', {
      class: 'uncollected-title sent-day',
      text: shortDay(shift.date, true)
    }),
    el('span', {
      class: 'mono note',
      text: `${shift.shiftStart}–${shift.shiftEnd}`
    }),
    el('span', {
      class: 'mono muted note',
      text: lengthText(shift.lengthMinutes)
    }),
    el('span', {
      class: shift.slots === null ? 'muted note' : 'mono note',
      text: shift.slots === null
        ? SLOTS_UNKNOWN
        : counted(shift.slots, 'volunteer slot')
    }),
    el('span', {
      class: 'uncollected-seen muted note',
      text: `Sent ${moment(shift.sentAt, timeZone)} by ${shift.sentBy}`
    })
  );
}

/** Return the shifts a run created for an opportunity.
 *
 * @param {Object} group The group from the API.
 * @param {Map} opportunities The run's opportunities, by need ID.
 * @param {string} timeZone The run's time zone.
 * @returns {HTMLElement} The section.
 */
function sentGroup(group, opportunities, timeZone) {
  const opportunity = opportunities.get(group.needId);
  const title = group.title === null ? group.needId : group.title;

  return el(
    'section',
    { class: 'uncollected-group' },
    el(
      'div',
      { class: 'uncollected-head' },
      el('h4', { text: title }),
      el('span', {
        class: 'mono muted meta',
        text: String(group.shifts.length)
      }),
      opportunity && opportunity.url
        ? el(
          'a',
          {
            class: 'role-link',
            href: opportunity.url,
            target: '_blank',
            rel: 'noreferrer noopener',
            'aria-label': `Open ${title} in Amplify`
          },
          icon('arrow-square-out')
        )
        : null
    ),
    el(
      'div',
      { class: 'uncollected-rows' },
      group.shifts.map((shift) => sentRow(shift, timeZone))
    )
  );
}

/** Return the Sent tab.
 *
 * @param {Object} state The screen's state. `state.sent` has the sent
 *     shifts from the API.
 * @returns {Array<Node>} The tab's content.
 */
export function sentView(state) {
  const { run, sent } = state;
  const opportunities = new Map(
    run.opportunities.map((each) => [each.needId, each])
  );

  return [
    el('p', { class: 'uncollected-lede muted meta', text: LEDE }),
    sent.length === 0
      ? el('p', { class: 'muted meta', text: NOTHING_SENT })
      : el(
        'div',
        { class: 'uncollected-groups' },
        sent.map(
          (group) => sentGroup(group, opportunities, run.window.timezone)
        )
      )
  ];
}
