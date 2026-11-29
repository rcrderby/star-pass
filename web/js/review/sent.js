/* The Sent tab: the shifts a run created in Amplify.
 *
 * Read-only, from the run's sent record.
 */

import { el, icon } from '../dom.js';
import { counted, lengthText, moment, shortDay } from '../format.js';

/* Shown above the shifts. */
const LEDE = (
  'The shifts this run created in Amplify, as Amplify was given them. '
  + 'A shift that was already in Amplify when the run was sent is not '
  + 'listed, because this run did not create it.'
);

/* Shown when the run created no shifts. */
const NOTHING_SENT = (
  'This run did not create any shifts in Amplify. Every shift it asked '
  + 'for was already there.'
);

/* Shown when a shift has no recorded volunteer count. */
const SLOTS_UNKNOWN = 'slots not recorded';

/** Return one shift a run created, as a row.
 *
 * @param {Object} shift A sent shift, as the contract lists it.
 * @param {string} timeZone The zone the run's times are read in.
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
        : counted(shift.slots, 'slot')
    }),
    el('span', {
      class: 'uncollected-seen muted note',
      text: `Sent ${moment(shift.sentAt, timeZone)} by ${shift.sentBy}`
    })
  );
}

/** Return the shifts a run created under one opportunity.
 *
 * @param {Object} group A group, as the contract lists it.
 * @param {Map} opportunities The run's opportunities, by need ID.
 * @param {string} timeZone The zone the run's times are read in.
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
 * @param {Object} state What the screen is showing. `state.sent` is
 *     the run's sent record, as the contract lists it.
 * @returns {Array<Node>} The tab's contents.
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
