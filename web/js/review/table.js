/* The run's events, a day at a time.
 *
 * Uses a grid, because each event has two rows, and the second is as
 * wide as the table. Set the `table`, `rowgroup`, `row`,
 * `columnheader`, and `cell` roles for screen readers.
 *
 * Each control calls 'context.onEdit', and the table is redrawn from
 * the response. Controls are disabled during a request, because two
 * edits at the same time could conflict.
 *
 * When `context.locked` is true, each field is text, and the select,
 * remove, and undo cells are empty.
 */

import { chooser, el, icon } from '../dom.js';
import { counted, lengthText, dayHeading } from '../format.js';
import { filled, phrase } from '../phrases.js';
import { Popover } from '../popover.js';
import { endFollowing, timeField } from './timepicker.js';

/* The number of columns, for screen readers. */
const COLUMNS = 8;

/* Each column's text, and a screen reader label for a column with no
 * text. */
const HEADERS = [
  ['', 'Select'],
  ['Calendar event', ''],
  ['Opportunity', ''],
  ['Shift start', ''],
  ['Shift end', ''],
  ['Length', ''],
  ['', 'Remove'],
  ['', 'Undo changes']
];

/** Return the button that shows a calendar event's note.
 *
 * Every row has this button if the calendar has notes, even when the
 * event has none. The API sets which calendars have notes.
 *
 * The note is shown as text, and never as HTML.
 *
 * @param {Object} event The event.
 * @returns {HTMLElement} The trigger, and the callout it opens.
 */
function calendarNote(event) {
  const trigger = el('button', {
    type: 'button',
    class: 'note-open',
    'aria-label': `${phrase('row', 'calendarNote')} for ${event.title}`
  }, icon('info'));

  return new Popover({
    trigger,
    width: 260,
    top: 26,
    contents: () => el(
      'span',
      { class: 'note-callout' },
      el('span', {
        class: 'note-callout-head micro muted',
        text: phrase('row', 'calendarNote')
      }),
      el('span', {
        class: event.calendarNote === null
          ? 'note-callout-body micro muted'
          : 'note-callout-body micro',
        text: event.calendarNote === null
          ? phrase('row', 'noCalendarNote')
          : event.calendarNote
      })
    )
  }).element;
}


/** Return the text for how a title matched its category.
 *
 * @param {Object} event The event.
 * @param {Map} categories The calendar's categories, by key.
 * @returns {HTMLElement|null} The text, or null when there is no match.
 */
function matchNote(event, categories) {
  if (event.match === null) {
    return null;
  }

  const category = categories.get(event.category);

  return el('span', {
    class: 'row-note micro muted',
    text: filled('matchKind', event.match.kind, {
      keyword: event.match.keyword,
      category: category ? category.label : event.category,
      score: event.match.score
    })
  });
}

/** Return the text for an event that repeats an earlier one.
 *
 * @param {Object} event The event.
 * @param {Map} byId Every event in the revision, by identifier.
 * @returns {HTMLElement|null} The text, or null.
 */
function duplicateNote(event, byId) {
  if (event.duplicateOf === null) {
    return null;
  }

  const earlier = byId.get(event.duplicateOf);

  return el(
    'span',
    { class: 'row-note row-note-notice micro' },
    icon('copy'),
    el('span', {
      text: filled('row', 'duplicate', {
        title: earlier ? earlier.title : event.duplicateOf
      })
    })
  );
}

/** Return the note under a shift time, naming the offset that set it.
 *
 * Shows the role's offset, which does not change when the user edits a
 * time.
 *
 * @param {string} which `offsetStart` or `offsetEnd`.
 * @param {number} minutes The opportunity's offset.
 * @returns {HTMLElement|null} The text, or null when the offset is 0.
 */
function offsetNote(which, minutes) {
  if (!minutes) {
    return null;
  }

  return el('span', {
    class: 'row-note row-note-accent micro',
    text: filled('row', which, {
      minutes: Math.abs(minutes),
      direction: minutes > 0 ? 'after' : 'before'
    })
  });
}

/* The value of the unassigned option. Categories never have an empty
 * key. */
const UNASSIGNED = '';

/** Return the opportunity chooser for one event.
 *
 * Shows all of the calendar's categories, including those that are not
 * in the run.
 *
 * **Use `mayUnassign` to show the unassigned option.** To prevent a
 * matched event from creating a shift, remove it from the run.
 *
 * An event with no match in the **collection** can be unassigned again
 * after its category is changed.
 *
 * @param {Object} event The event.
 * @param {Object} context The table's data and event handlers.
 * @returns {HTMLElement} The chooser.
 */
function opportunityChooser(event, context) {
  if (context.locked) {
    const category = context.categoriesByKey.get(event.category);

    return el('span', {
      class: 'locked-value',
      text: event.category === null
        ? phrase('row', 'unassigned')
        : (category ? category.label : event.category)
    });
  }

  return chooser(el('select', {
    class: 'input',
    disabled: context.busy,
    'aria-label': `Opportunity for ${event.title}`,
    onchange: (changed) => context.onEdit(
      changed.target.value === UNASSIGNED
        ? { op: 'unassign', eventIds: [event.id] }
        : {
          op: 'set_category',
          eventIds: [event.id],
          category: changed.target.value
        }
    )
  }, [
    event.mayUnassign
      ? el('option', {
        value: UNASSIGNED,
        text: phrase('row', 'unassigned'),
        selected: event.category === null
      })
      : null,
    context.categories.map((category) => el('option', {
      value: category.key,
      text: category.label,
      selected: category.key === event.category
    }))
  ]));
}

/** Return one role sub-row: an opportunity this event creates under.
 *
 * @param {Object} event The event it belongs to.
 * @param {Object} role One of the event's roles.
 * @param {Object} context The table's data and event handlers.
 * @returns {HTMLElement} The sub-row.
 */
function roleRow(event, role, context) {
  const opportunity = context.opportunities.get(role.needId);

  return el(
    'div',
    { class: 'role-row', role: 'row' },
    el(
      'span',
      { class: 'role-chip-cell', role: 'cell' },
      icon('arrow-elbow-down-right'),
      el('span', {
        class: 'role-chip',
        text: opportunity ? opportunity.title : role.needId
      }),
      opportunity && opportunity.url
        ? el(
          'a',
          {
            class: 'role-link',
            href: opportunity.url,
            target: '_blank',
            rel: 'noreferrer noopener',
            'aria-label': `Open ${opportunity.title} in Amplify`
          },
          icon('arrow-square-out')
        )
        : null
    ),
    el('span', {
      class: 'role-time mono micro muted',
      role: 'cell',
      text: filled('row', 'shiftTime', {
        start: event.shiftStart,
        end: event.shiftEnd,
        minutes: event.lengthMinutes
      })
    }),
    el(
      'span',
      { class: 'role-slots', role: 'cell' },
      context.locked
        ? el('span', { class: 'mono', text: String(role.slots) })
        : el('input', {
          class: 'input mono',
          type: 'text',
          inputMode: 'numeric',
          value: String(role.slots),
          disabled: context.busy,
          'aria-label': `Volunteer count for ${
            opportunity ? opportunity.title : role.needId
          }`,
          onchange: (changed) => {
            const wanted = Number(changed.target.value);

            /* A volunteer count must be a whole number above 0. For any
             * other value, restore the previous count. */
            if (!Number.isInteger(wanted) || wanted < 1) {
              changed.target.value = String(role.slots);

              return;
            }

            if (wanted !== role.slots) {
              context.onEdit({
                op: 'set_slots',
                eventIds: [event.id],
                needId: role.needId,
                slots: wanted
              });
            }
          }
        }),
      el('span', { class: 'muted micro', text: 'slots' })
    ),
    el(
      'span',
      { class: 'role-edited', role: 'cell' },
      role.edited && context.locked
        ? el('span', { class: 'muted micro', text: 'edited' })
        : null,
      role.edited && !context.locked
        ? [
          el('span', { class: 'muted micro', text: 'edited,' }),
          el(
            'button',
            {
              type: 'button',
              class: 'btn btn-ghost micro',
              disabled: context.busy,
              title: 'Put this back to what the opportunity asks for',
              onclick: () => context.onEdit({
                op: 'reset_slots',
                eventIds: [event.id]
              })
            },
            'undo'
          )
        ]
        : null
    )
  );
}

/** Return an event's two rows.
 *
 * @param {Object} event The event.
 * @param {Object} context The table's data and event handlers.
 * @returns {Array<HTMLElement>} The main row and its details row.
 */
function eventRows(event, context) {
  const { categoriesByKey, byId } = context;
  const capped = event.cappedAt !== null;
  const endsFirst = event.lengthMinutes <= 0;

  /* An event can both repeat another event and block the send. The
   * stylesheet uses the alert color for an event with both classes. */
  const marks = ['row-card', 'event-row'];

  if (event.duplicateOf !== null) {
    marks.push('event-row-repeat');
  }

  if (event.blocking) {
    marks.push('event-row-blocking');
  }

  const main = el(
    'div',
    {
      class: marks.join(' '),
      role: 'row'
    },
    el(
      'span',
      { class: 'cell-check', role: 'cell' },
      context.locked ? null : el('button', {
        type: 'button',
        class: context.selection.has(event.id)
          ? 'checkbox checkbox-on'
          : 'checkbox',
        role: 'checkbox',
        'aria-checked': String(context.selection.has(event.id)),
        'aria-label': `Select ${event.title}`,
        onclick: () => context.onToggleSelected(event.id)
      })
    ),
    el(
      'span',
      { class: 'cell-title', role: 'cell' },
      el('span', { class: 'row-title', text: event.title }),
      el(
        'span',
        { class: 'row-note row-note-line' },
        el('span', {
          class: 'mono micro muted',
          text: filled('row', 'calendarTimes', {
            start: event.calendarStart,
            end: event.calendarEnd
          })
        }),
        context.calendarNotes ? calendarNote(event) : null
      ),
      event.blocking
        ? el(
          'span',
          { class: 'row-note row-note-alert micro' },
          icon('warning-circle'),
          el('span', { text: phrase('row', 'noOpportunity') })
        )
        : null,
      matchNote(event, categoriesByKey),
      duplicateNote(event, byId)
    ),
    el(
      'span',
      { class: 'cell-opportunity', role: 'cell' },
      opportunityChooser(event, context)
    ),
    el(
      'span',
      { class: 'cell-time', role: 'cell' },
      context.locked
        ? el('span', { class: 'mono locked-value', text: event.shiftStart })
        : timeField({
          value: event.shiftStart,
          label: `Shift start for ${event.title}`,
          busy: context.busy,
          onChoose: (time) => {
            const started = { op: 'set_start', eventIds: [event.id], time };
            const landing = endFollowing(
              event.shiftStart,
              event.shiftEnd,
              time
            );

            /* Move the end time first. Operations are applied in order,
             * and an operation is refused if the shift does not end
             * after it starts. */
            context.onEdit(
              landing === null
                ? started
                : [
                  { op: 'set_end', eventIds: [event.id], time: landing },
                  started
                ]
            );
          }
        }),
      offsetNote('offsetStart', context.offsetOf(event).start)
    ),
    el(
      'span',
      { class: 'cell-time', role: 'cell' },
      context.locked
        ? el('span', { class: 'mono locked-value', text: event.shiftEnd })
        : timeField({
          value: event.shiftEnd,
          label: `Shift end for ${event.title}`,
          busy: context.busy,
          onChoose: (time) => context.onEdit({
            op: 'set_end',
            eventIds: [event.id],
            time
          })
        }),
      offsetNote('offsetEnd', context.offsetOf(event).end)
    ),
    el(
      'span',
      { class: 'cell-length', role: 'cell' },
      el('span', {
        class: endsFirst ? 'mono row-length-alert' : 'mono',
        text: endsFirst ? 'ends first' : lengthText(event.lengthMinutes)
      }),
      endsFirst
        ? el('span', {
          class: 'row-note row-note-alert micro',
          text: phrase('row', 'endsFirst')
        })
        : null,
      capped
        ? el('span', {
          class: 'row-note micro muted',
          text: filled('row', 'capped', { minutes: event.cappedAt })
        })
        : null
    ),
    el(
      'span',
      { class: 'cell-remove', role: 'cell' },
      context.locked ? null : el(
        'button',
        {
          type: 'button',
          class: 'btn btn-ghost btn-icon row-remove',
          disabled: context.busy,
          'aria-label': `Remove ${event.title} from this run`,
          title: 'Remove from this run',
          onclick: () => context.onEdit({
            op: 'remove',
            eventIds: [event.id]
          })
        },
        icon('trash')
      )
    ),
    el(
      'span',
      { class: 'cell-undo', role: 'cell' },
      /* Show the undo button only if an undo would change the event.
       * Keep the empty cell, so that the columns stay aligned. */
      event.edited && !context.locked
        ? el(
          'button',
          {
            type: 'button',
            class: 'btn btn-ghost micro',
            disabled: context.busy,
            title: 'Restore this row\'s collected opportunity, shift '
              + 'times, and volunteer count',
            onclick: () => context.onEdit({
              op: 'undo',
              eventIds: [event.id]
            })
          },
          icon('arrow-counter-clockwise'),
          'Undo'
        )
        : null
    )
  );

  const details = el(
    'div',
    { class: 'event-details', role: 'row' },
    el(
      'span',
      { class: 'event-details-cell', role: 'cell' },
      event.roles.map((role) => roleRow(event, role, context))
    )
  );

  return [main, details];
}

/** Return one day's group of events.
 *
 * @param {string} day The day, as an ISO date.
 * @param {Array<Object>} events What falls on it.
 * @param {Object} context The table's data and event handlers.
 * @returns {HTMLElement} The group.
 */
function dayGroup(day, events, context) {
  const shifts = events.reduce(
    (total, event) => total + event.roles.length,
    0
  );
  const collapsed = context.collapsed.has(day);

  /* Show the number of selected events in a closed group, because its
   * rows are hidden. The toolbar's count does not include them, and
   * 'Select all' can select them. */
  const chosen = collapsed
    ? events.filter((event) => context.selection.has(event.id)).length
    : 0;

  const body = el(
    'div',
    { class: 'day-body' },
    el(
      'div',
      { class: 'day-body-inner' },
      events.map((event) => eventRows(event, context))
    )
  );

  const heading = el(
    'button',
    {
      type: 'button',
      class: 'day-heading',
      'aria-expanded': String(!collapsed),
      onclick: () => context.onToggleDay(day)
    },
    icon(collapsed ? 'caret-right' : 'caret-down'),
    el('span', { class: 'day-heading-name', text: dayHeading(day) }),
    el('span', {
      class: 'day-heading-count muted micro',
      text: `${counted(events.length, 'event')},`
        + ` ${counted(shifts, 'shift')}`
        + (chosen > 0 ? `, ${chosen} selected` : '')
    })
  );

  const group = el(
    'div',
    { class: 'day-group', role: 'rowgroup' },
    el('div', { class: 'day-heading-row', role: 'row' },
      el('span', { class: 'day-heading-cell', role: 'cell' }, heading)),
    body
  );

  /* Animate 'grid-template-rows', because the group's height is
   * unknown. The Content-Security-Policy does not allow style
   * attributes, so set the style in JavaScript. */
  body.style.setProperty('grid-template-rows', collapsed ? '0fr' : '1fr');

  return group;
}

/** Return the table's own header row.
 *
 * @returns {HTMLElement} The row.
 */
function headerRow() {
  return el(
    'div',
    { class: 'table-head', role: 'row' },
    HEADERS.map(([words, label]) => el('span', {
      class: 'table-head-cell',
      role: 'columnheader',
      'aria-label': words === '' ? label : null,
      text: words
    }))
  );
}

/** Return the run's events, grouped by day.
 *
 * @param {Array<Object>} events The events to show, after filtering.
 * @param {Object} context The table's data and event handlers.
 * @returns {HTMLElement} The table.
 */
export function reviewTable(events, context) {
  const days = new Map();

  for (const event of events) {
    if (!days.has(event.date)) {
      days.set(event.date, []);
    }

    days.get(event.date).push(event);
  }

  return el(
    'div',
    {
      class: 'review-table',
      role: 'table',
      'aria-colcount': String(COLUMNS),
      'aria-label': 'Shifts this run would create'
    },
    headerRow(),
    [...days.entries()].map(
      ([day, onThatDay]) => dayGroup(day, onThatDay, context)
    )
  );
}
