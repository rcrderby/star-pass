/* What you can do to several rows at once.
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
  'These rows do not have a common opportunity. To set the volunteer '
  + 'count, select rows that share an opportunity.'
);

/** Return the events the selection names.
 *
 * @param {Object} state The screen's state.
 * @returns {Array<Object>} Them, in the run's own order.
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
 * @returns {Array<string>} Their identifiers.
 */
export function undoable(state) {
  return selected(state)
    .filter((event) => event.edited)
    .map((event) => event.id);
}

/** Return the opportunities every selected event serves.
 *
 * Returns only the roles that every selected event has. The service
 * refuses the entire 'set_slots' operation if an event does not have
 * the role.
 *
 * @param {Array<Object>} events The selected events.
 * @returns {Array<string>} Need IDs, in the first event's own order.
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

/** Return the slots controls: which opportunity, and how many.
 *
 * Each role has its own field, because its volunteer count can be
 * different.
 *
 * The field is cleared after use, because the selected events can have
 * different counts.
 *
 * @param {Array<string>} shared Need IDs every selected event serves.
 * @param {Map} opportunities What each need ID is called.
 * @param {boolean} busy Whether a call is in flight.
 * @param {Function} onSetSlots What applying does.
 * @returns {HTMLElement} The pair, wrapped so they wrap together.
 */
function slotsControls(shared, opportunities, busy, onSetSlots) {
  const none = shared.length === 0;
  const role = el(
    'select',
    {
      class: 'input slots-role',
      disabled: busy || none,
      title: none ? NO_SHARED_ROLE : null,
      'aria-label': 'Opportunity to set the volunteer count for'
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
    'aria-label': 'Volunteer count for selected rows',
    onchange: (event) => {
      const count = Number(event.target.value);

      /* A volunteer count must be a whole number above 0. */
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
    el('span', { class: 'muted micro', text: 'slots' })
  );
}

/** Return the toolbar shown while rows are selected.
 *
 * @param {Object} state The screen's state.
 * @param {Object} context The table's data, which has the categories
 *     and opportunities.
 * @param {Object} handlers What each control does.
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
        title: 'Put every role back to the slots its category asked for',
        onclick: handlers.onResetSlots
      },
      icon('arrow-counter-clockwise'),
      'Default slots'
    ),
    el(
      'button',
      {
        type: 'button',
        class: 'btn btn-secondary',
        disabled: busy || undoing === 0,
        title: undoing === 0
          ? 'The selected rows have no edits'
          : 'Restore the collected opportunity, shift times, and '
            + `volunteer count for ${counted(undoing, 'row')}`,
        onclick: handlers.onUndo
      },
      icon('arrow-counter-clockwise'),
      'Undo edits'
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
