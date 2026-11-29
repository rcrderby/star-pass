/* Choosing a shift time.
 *
 * Lists every time in the day, in 15-minute steps.
 *
 * The up and down arrow keys change the time, and Enter saves it.
 */

import { el, icon } from '../dom.js';
import { closeAnyPopover, Popover } from '../popover.js';

/* The length of a step, and the number of minutes in a day. */
const STEP = 15;
const IN_A_DAY = 24 * 60;

/* The design's width for the list. */
const WIDTH = 132;

/* The last time in the day. A shift must end on the same day. */
const LAST_MINUTE = IN_A_DAY - 1;

/** Return a count of minutes as a clock reads it.
 *
 * @param {number} minutes Minutes since midnight.
 * @returns {string} `HH:MM`.
 */
function asClock(minutes) {
  const whole = ((minutes % IN_A_DAY) + IN_A_DAY) % IN_A_DAY;
  const hours = String(Math.floor(whole / 60)).padStart(2, '0');
  const rest = String(whole % 60).padStart(2, '0');

  return `${hours}:${rest}`;
}

/** Return a clock time as minutes since midnight.
 *
 * @param {string} clock `HH:MM`.
 * @returns {number|null} The minutes, or null when it is not a time.
 */
function asMinutes(clock) {
  const parts = /^(\d{1,2}):(\d{2})$/.exec(clock.trim());

  if (parts === null) {
    return null;
  }

  const hours = Number(parts[1]);
  const rest = Number(parts[2]);

  if (hours > 23 || rest > 59) {
    return null;
  }

  return (hours * 60) + rest;
}

/** Return every time the list offers.
 *
 * @returns {Array<string>} The whole day, a step apart.
 */
function everyStep() {
  const times = [];

  for (let minutes = 0; minutes < IN_A_DAY; minutes += STEP) {
    times.push(asClock(minutes));
  }

  return times;
}

/** Put the list where the time it is showing is, as it opens.
 *
 * Scrolls the list to the current time.
 *
 * Centers it, to show the times before and after it.
 *
 * @param {HTMLElement} panel The list, once it is on the page.
 * @param {string} clock The field's value.
 * @returns {void}
 */
function showTime(panel, clock) {
  const minutes = asMinutes(clock);
  /* Round to the nearest step, because the field can have a time that
   * is not in the list. */
  const index = Math.min(
    panel.children.length - 1,
    Math.max(0, Math.round((minutes === null ? 0 : minutes) / STEP))
  );
  const option = panel.children[index];

  if (option === undefined) {
    return;
  }

  panel.scrollTop = option.offsetTop
    - ((panel.clientHeight - option.offsetHeight) / 2);
}

/** Return where a shift's end goes when its start is moved onto it.
 *
 * If the new start time is not before the end time, moves the end time
 * to keep the shift's length.
 *
 * **A shift must end on the same day.** Returns null if the new end
 * time would be after 23:59, so that the service refuses the new start
 * time. Do not change the shift's length here.
 *
 * @param {string} shiftStart The start as it stands, `HH:MM`.
 * @param {string} shiftEnd The end as it stands.
 * @param {string} chosen The start that was chosen.
 * @returns {string|null} The new end time, or null when it does not
 *     change.
 */
export function endFollowing(shiftStart, shiftEnd, chosen) {
  const started = asMinutes(shiftStart);
  const ended = asMinutes(shiftEnd);
  const moving = asMinutes(chosen);

  if (started === null || ended === null || moving === null) {
    return null;
  }

  if (moving < ended) {
    return null;
  }

  const landing = moving + (ended - started);

  return landing > LAST_MINUTE ? null : asClock(landing);
}

/** Return a shift time field, and the list that opens beside it.
 *
 * @param {Object} options What it edits.
 * @param {string} options.value The time now, as `HH:MM`.
 * @param {string} options.label What the field is called.
 * @param {boolean} options.busy Whether an edit is in flight.
 * @param {Function} options.onChoose Called once, with the new time.
 * @returns {HTMLElement} The field and its list.
 */
export function timeField({ value, label, busy, onChoose }) {
  const field = el('input', {
    class: 'input mono',
    type: 'text',
    value,
    disabled: busy,
    'aria-label': label,
    autocomplete: 'off'
  });

  /* Send only one edit from each field. Selecting a time also causes a
   * blur event, which would send the edit again. */
  let sent = false;

  /** Send one edit from this field.
   *
   * @param {string} time What was chosen.
   * @returns {void}
   */
  function fire(time) {
    if (sent) {
      return;
    }

    sent = true;
    onChoose(time);
  }

  /** Save the field's value, if it is new and valid.
   *
   * @returns {void}
   */
  function commit() {
    const minutes = asMinutes(field.value);

    if (minutes === null) {
      /* The value is not a time, so restore the previous value. */
      field.value = value;

      return;
    }

    const chosen = asClock(minutes);

    if (chosen !== value) {
      fire(chosen);
    } else {
      field.value = chosen;
    }
  }

  /** Move the time by one step and show it, without committing.
   *
   * @param {number} steps How many steps, signed.
   * @returns {void}
   */
  function nudge(steps) {
    const from = asMinutes(field.value);

    field.value = asClock(
      (from === null ? 0 : from) + (steps * STEP)
    );
  }

  field.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
      event.preventDefault();
      nudge(event.key === 'ArrowUp' ? 1 : -1);
    } else if (event.key === 'Enter') {
      event.preventDefault();
      closeAnyPopover();
      commit();
    }
  });

  /* Also save the value when the user leaves the field. */
  field.addEventListener('blur', commit);

  const popover = new Popover({
    trigger: field,
    width: WIDTH,
    top: 40,
    bindClick: false,
    contents: () => everyStep().map((time) => el('button', {
      type: 'button',
      class: time === value ? 'time-option time-option-now' : 'time-option',
      text: time,
      /* Use 'mousedown', which is before the field's blur event. */
      onmousedown: (event) => {
        event.preventDefault();
        closeAnyPopover();

        if (time !== value) {
          field.value = time;
          fire(time);
        }
      }
    }))
  });

  /* Open the list when the field has focus. */
  if (!busy) {
    field.addEventListener('focus', () => {
      popover.show();
      showTime(popover.panel, field.value);
    });
  }

  /* Show an icon for the list. It ignores clicks, so that they reach
   * the field. */
  popover.element.classList.add('time-field');
  popover.element.append(icon('clock'));

  return popover.element;
}
