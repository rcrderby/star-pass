/* The toolbar for the selected events.
 *
 * Shown below the main toolbar, so that the user can search and change
 * the selection.
 *
 * **These controls change every selected row**, including hidden rows,
 * so show the number that are hidden.
 *
 * Each control sends **one** operation for all of the selected events.
 * The service applies all of it or none of it.
 */

import { chooser, el, icon } from '../dom.js';
import { counted } from '../format.js';

/* The number of minutes for a nudge, which the buttons also show. */
const NUDGE_MINUTES = 15;

/* The message when the selected events have no opportunity in common. */
const NO_SHARED_ROLE = (
  'These events do not share an opportunity. To set the volunteer '
  + 'slots, select events that share one.'
);

/** Return the selected events.
 *
 * @param {Object} state The screen's state.
 * @returns {Array<Object>} The events, in the run's order.
 */
function selected(state) {
  return state.events.filter((event) => state.selection.has(event.id));
}

/** Return the selected events that an undo would change.
 *
 * Use only these events for an undo, so that the change log does not
 * include others.
 *
 * @param {Object} state The screen's state.
 * @returns {Array<string>} The events' IDs.
 */
export function undoable(state) {
  return selected(state)
    .filter((event) => event.edited)
    .map((event) => event.id);
}

/** Return the opportunities that the selected events share.
 *
 * Returns only the roles that every selected event has. The service
 * refuses the entire 'set_slots' operation if an event does not have
 * the role.
 *
 * @param {Array<Object>} events The selected events.
 * @returns {Array<string>} The need IDs, in the first event's order.
 */
function sharedRoles(events) {
  const [first, ...rest] = events;

  if (first === undefined) {
    return [];
  }

  return first.roles
    .map((role) => role.needId)
    .filter((needId) => rest.every(
      (event) => event.roles.some((role) => role.needId === needId)
    ));
}

/** Return the fields for an opportunity and its volunteer slots.
 *
 * Each role has its own field, because its volunteer slots can be
 * different.
 *
 * The field is cleared after use, because the selected events can have
 * different counts.
 *
 * @param {Array<string>} shared The need IDs that the events share.
 * @param {Map} opportunities The opportunities, by need ID.
 * @param {boolean} busy Whether a request is in progress.
 * @param {Function} onSetSlots Sets the volunteer slots.
 * @returns {HTMLElement} The fields, which wrap together.
 */
function slotsControls(shared, opportunities, busy, onSetSlots) {
  const none = shared.length === 0;
  const role = el(
    'select',
    {
      class: 'input slots-role',
      disabled: busy || none,
      title: none ? NO_SHARED_ROLE : null,
      'aria-label': 'Opportunity for the volunteer slots'
    },
    none
      ? el('option', { value: '', text: 'No shared opportunity' })
      : shared.map((needId) => {
        const opportunity = opportunities.get(needId);

        return el('option', {
          value: needId,
          text: opportunity ? opportunity.title : needId
        });
      })
  );

  const wanted = el('input', {
    class: 'input mono slots-field',
    type: 'text',
    inputMode: 'numeric',
    disabled: busy || none,
    placeholder: '0',
    'aria-label': 'Volunteer slots for the selected events',
    onchange: (event) => {
      const count = Number(event.target.value);

      /* The number of volunteer slots must be a whole number above 0. */
      event.target.value = '';

      if (Number.isInteger(count) && count > 0) {
        onSetSlots(role.value, count);
      }
    }
  });

  return el(
    'span',
    { class: 'slots-group' },
    chooser(role),
    wanted,
    el('span', { class: 'muted micro', text: 'volunteer slots' })
  );
}

/** Return the toolbar for the selected events.
 *
 * @param {Object} state The screen's state.
 * @param {Object} context The table's data, which has the categories
 *     and opportunities.
 * @param {Object} handlers The toolbar's handlers.
 * @param {number} hidden The number of selected events that are hidden.
 * @returns {HTMLElement} The toolbar.
 */
export function selectionToolbar(state, context, handlers, hidden = 0) {
  const { categories, opportunities } = context;
  const chosen = state.selection.size;
  const busy = state.busy;
  const shared = sharedRoles(selected(state));
  const undoing = undoable(state).length;

  const categoryChooser = el(
    'select',
    {
      class: 'input',
      disabled: busy,
      'aria-label': 'Set the opportunity for every selected event',
      onchange: (event) => {
        const category = event.target.value;

        /* Clear the category, because the selected events can have
         * different ones. */
        event.target.value = '';

        if (category !== '') {
          handlers.onSetCategory(category);
        }
      }
    },
    el('option', { value: '', text: 'Set opportunity for all' }),
    categories.map((category) => el('option', {
      value: category.key,
      text: category.label
    }))
  );

  return el(
    'div',
    { class: 'toolbar toolbar-selection card elev-sm', role: 'toolbar' },
    el('span', {
      class: 'selection-count',
      text: `${chosen} selected`
    }),
    hidden > 0
      ? el('span', {
        class: 'selection-hidden muted meta',
        text: `· ${hidden} not shown`
      })
      : null,
    chooser(categoryChooser),
    el(
      'button',
      {
        type: 'button',
        class: 'btn btn-secondary',
        disabled: busy,
        onclick: () => handlers.onNudge(-NUDGE_MINUTES)
      },
      icon('arrow-left'),
      `${NUDGE_MINUTES} min earlier`
    ),
    el(
      'button',
      {
        type: 'button',
        class: 'btn btn-secondary',
        disabled: busy,
        onclick: () => handlers.onNudge(NUDGE_MINUTES)
      },
      `${NUDGE_MINUTES} min later`,
      icon('arrow-right')
    ),
    slotsControls(shared, opportunities, busy, handlers.onSetSlots),
    el(
      'button',
      {
        type: 'button',
        class: 'btn btn-secondary',
        disabled: busy,
        title: 'Reset the volunteer slots to the defaults',
        onclick: handlers.onResetSlots
      },
      icon('arrow-counter-clockwise'),
      'Reset volunteer slots'
    ),
    el(
      'button',
      {
        type: 'button',
        class: 'btn btn-secondary',
        disabled: busy || undoing === 0,
        title: undoing === 0
          ? 'The selected events have no changes'
          : 'Restore the collected opportunity, shift times, and '
            + `volunteer slots for ${counted(undoing, 'event')}`,
        onclick: handlers.onUndo
      },
      icon('arrow-counter-clockwise'),
      'Undo changes'
    ),
    el(
      'button',
      {
        type: 'button',
        class: 'btn btn-secondary btn-danger',
        disabled: busy,
        onclick: handlers.onRemove
      },
      icon('trash'),
      'Remove'
    ),
    el(
      'button',
      {
        type: 'button',
        class: 'btn btn-ghost selection-clear',
        onclick: handlers.onClear
      },
      'Clear selection'
    )
  );
}
