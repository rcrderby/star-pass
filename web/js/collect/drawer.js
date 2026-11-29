/* The drawer to collect events, with a calendar and a window.
 *
 * **Do not use the browser's time zone for dates.** Use `format.today`
 * to get the current date. The user selects the last day, and the
 * request uses the day after it. The drawer shows both.
 *
 * The search terms are read-only.
 *
 * **When collecting a run again, the calendar and window cannot
 * change**, because `POST /runs/{id}/recollect` does not include them.
 * The controls are disabled.
 *
 * **Prevent repeated requests.** Collections do not use an
 * `Idempotency-Key`, so a repeated request could create another run.
 * Disable the controls during a request.
 */

import { el, fill, icon } from '../dom.js';
import {
  dayAfter,
  longDay,
  monthWindow,
  spanDays
} from '../format.js';
import { Modal } from '../modal.js';

/* The preset windows. A date that the user enters changes the preset to
 * `custom`. */
const THIS_MONTH = 'this';
const NEXT_MONTH = 'next';
const CUSTOM = 'custom';

const PRESETS = [
  { key: THIS_MONTH, words: 'This month', ahead: 0 },
  { key: NEXT_MONTH, words: 'Next month', ahead: 1 },
  { key: CUSTOM, words: 'Custom', ahead: null }
];

const TITLE = 'Collect League Calendar Events';
const LEDE = 'Creates a list of events to review. No data is sent to '
  + 'Amplify.';

/* The message when a date is missing. The button is disabled. */
const DAYS_NEEDED = 'A first day and a last day are required.';

/* The text below the window when collecting a run again. */
const THE_RUNS_OWN_WINDOW = (
  'Collecting a run again uses the same calendar and date range. To '
  + 'use a different calendar or date range, start a new run.'
);

/* Under the window control, where the calendar control has its own. */
const WINDOW_IS_FIXED = 'Set when the run was collected.';

/** Return what to call the zone note.
 *
 * Shows the name of the service's time zone.
 *
 * @param {string} timezone The zone the configuration reports.
 * @returns {string} The note.
 */
function zoneNote(timezone) {
  return `Dates are in the ${timezone} time zone.`;
}

/** Return what the window's search leaves out.
 *
 * @param {Array<string>} excluded The terms that exclude titles from a
 *     collection.
 * @returns {Array<Array>} An icon name and a sentence, per note.
 */
function windowNotes(excluded) {
  const terms = excluded.map((term) => `"${term}"`).join(', ');

  return [
    [
      'funnel',
      `Events with ${terms} in the title, events with no title, and `
      + 'all-day events are not collected. They are in the "Not '
      + 'Collected" tab.'
    ]
  ];
}

/** Return the warning shown when collecting again replaces a run.
 *
 * Always show this when collecting a run again, even if it has no
 * changes.
 *
 * @param {number} changes The number of changes in the current
 *     revision.
 * @returns {string} The text.
 */
function replaceWarning(changes) {
  if (changes === 0) {
    return (
      'Collecting again adds a new revision with the current League '
      + 'Calendar events. Earlier revisions do not change.'
    );
  }

  return (
    'Collecting again adds a new revision with the current League '
    + 'Calendar events. The new revision does not include your '
    + `${changes} change${changes === 1 ? '' : 's'}. Earlier revisions `
    + 'do not change, and you may revert to one.'
  );
}

/**
 * The drawer to collect events.
 */
export class CollectDrawer {
  /** Set up the drawer.
   *
   * @param {Object} what What it is being opened over.
   * @param {Object} what.config The configuration, with the calendars
   *     and the time zone.
   * @param {Object} [what.run] The run to collect again. Its calendar,
   *     window, and number of changes are shown.
   * @param {Object} handlers What leaving it does.
   * @param {Function} handlers.onStarted Called with the job and the
   *     calendar.
   */
  constructor({ config, run = null }, handlers) {
    this.config = config;
    this.run = run;
    this.handlers = handlers;

    /* Show the run's window. Use `lastDay` from the API, and do not
     * calculate it from `end`. */
    const start = run === null
      ? monthWindow(config.timezone, 0)
      : { first: run.window.start, last: run.window.lastDay };

    this.state = {
      /* Use the run's calendar, with no preset. */
      calendar: run === null ? config.calendars[0].key : run.calendar,
      preset: run === null ? THIS_MONTH : null,
      first: start.first,
      last: start.last,
      busy: false,
      failure: null
    };

    this.panel = el('div', {
      class: 'drawer',
      role: 'dialog',
      'aria-modal': 'true',
      'aria-label': TITLE
    });

    this.modal = new Modal(this.panel, {
      scrimClass: 'scrim',
      onClose: () => this.leave()
    });

    this.draw();
  }

  /** Put the drawer on screen.
   *
   * @param {Node} parent The parent element.
   * @returns {void}
   */
  open(parent) {
    this.modal.open(parent);
  }

  /** Close it, unless a request is in the air.
   *
   * Do not close the drawer during a request, because it shows any
   * error.
   *
   * @returns {void}
   */
  leave() {
    if (this.state.busy) {
      this.draw();

      return;
    }

    this.modal.dismiss();
  }

  /** Return the number of changes in the current revision.
   *
   * Counts the changes in the current revision, which the service also
   * checks.
   *
   * @returns {number} The number of changes, or 0 for a new run.
   */
  changes() {
    if (this.run === null) {
      return 0;
    }

    return this.run.log.filter(
      (entry) => entry.revision === this.run.currentRevision
    ).length;
  }

  /** Return whether the window is valid.
   *
   * @returns {boolean} Whether the last day is not before the first.
   */
  valid() {
    return spanDays(this.state.first, this.state.last) > 0;
  }

  /** Choose a calendar.
   *
   * @param {string} key Which one.
   * @returns {void}
   */
  chooseCalendar(key) {
    this.state.calendar = key;
    this.draw();
  }

  /** Choose a window preset, or move to a custom window.
   *
   * @param {Object} preset The preset chosen.
   * @returns {void}
   */
  choosePreset(preset) {
    this.state.preset = preset.key;

    if (preset.ahead !== null) {
      const window = monthWindow(this.config.timezone, preset.ahead);

      this.state.first = window.first;
      this.state.last = window.last;
    }

    this.draw();
  }

  /** Set a date from the user.
   *
   * Changes the preset to custom.
   *
   * If the last day is before the first day, changes it to the day
   * after the first day. **Only the last day changes**, even if the
   * user entered it.
   *
   * **Does not change the other date when a date is empty.** The drawer
   * shows a message for the missing date.
   *
   * @param {string} which `first` or `last`.
   * @param {string} value The date typed.
   * @returns {void}
   */
  setDay(which, value) {
    this.state[which] = value;
    this.state.preset = CUSTOM;

    /* If the last day is before the first day, change it to the day
     * after the first day.
     *
     * Do this only if there are two dates. */
    if (
      this.state.first !== ''
      && this.state.last !== ''
      && !this.valid()
    ) {
      this.state.last = dayAfter(this.state.first);
    }

    this.draw();
  }

  /** Start the collection, and pass its job to 'onStarted'.
   *
   * @returns {Promise<void>} Resolves when the job exists, or the
   *     drawer shows why it was refused.
   */
  async start() {
    this.state.busy = true;
    this.state.failure = null;
    this.draw();

    const asked = {
      calendar: this.state.calendar,
      expectedChangeCount: this.changes()
    };

    /* Collecting a run again does not use a window. */
    if (this.run === null) {
      asked.window = {
        start: this.state.first,
        end: dayAfter(this.state.last)
      };
    }

    try {
      const job = await this.handlers.onCollect(asked);

      this.modal.dismiss();
      this.handlers.onStarted(job, this.state.calendar);
    } catch (error) {
      /* There is no job, so show the error in the drawer. The user can
       * change the window. */
      this.state.busy = false;
      this.state.failure = error;

      /* Read the run again to update its number of changes. Otherwise,
       * the service would refuse the next request too.
       *
       * Do not retry automatically. The user must review the new
       * number. */
      await this.reread();

      this.draw();
    }
  }

  /** Read the run again, if possible.
   *
   * If this fails, keep showing the first error.
   *
   * @returns {Promise<void>} When it has been read, or has not.
   */
  async reread() {
    if (this.run === null || this.handlers.onReread === undefined) {
      return;
    }

    try {
      this.run = await this.handlers.onReread();
    } catch (error) {
      console.error(error);
    }
  }

  /** Return the calendar control.
   *
   * @returns {HTMLElement} The field.
   */
  calendarField() {
    const { calendars } = this.config;

    return el(
      'div',
      { class: 'field' },
      el('label', { class: 'field-label', text: 'Calendar' }),
      el(
        'div',
        { class: 'seg', role: 'group', 'aria-label': 'Calendar' },
        calendars.map((calendar) => el(
          'button',
          {
            type: 'button',
            class: 'seg-opt drawer-seg-opt',
            'aria-pressed': String(this.state.calendar === calendar.key),
            /* When collecting again, show the calendars but disable
             * them. */
            disabled: this.state.busy || this.run !== null,
            onclick: () => this.chooseCalendar(calendar.key)
          },
          calendar.key
        ))
      )
    );
  }

  /** Return the window presets.
   *
   * @returns {HTMLElement} The field.
   */
  presetField() {
    return el(
      'div',
      { class: 'field' },
      el('label', { class: 'field-label', text: 'Date range' }),
      el(
        'div',
        { class: 'seg', role: 'group', 'aria-label': 'Date range' },
        PRESETS.map((preset) => el(
          'button',
          {
            type: 'button',
            class: 'seg-opt drawer-seg-opt',
            'aria-pressed': String(this.state.preset === preset.key),
            /* Disable the presets when collecting again, because the
             * window cannot change. */
            disabled: this.state.busy || this.run !== null,
            onclick: () => this.choosePreset(preset)
          },
          preset.words
        ))
      ),
      this.run === null
        ? null
        : el('span', {
          class: 'field-note muted micro',
          text: WINDOW_IS_FIXED
        })
    );
  }

  /** Return one of the two date fields.
   *
   * @param {string} which `first` or `last`.
   * @param {string} words The field's label.
   * @returns {HTMLElement} The field.
   */
  dayField(which, words) {
    return el(
      'div',
      { class: 'field' },
      el('label', { class: 'field-label', for: `day-${which}`, text: words }),
      el('input', {
        id: `day-${which}`,
        class: 'input mono',
        type: 'date',
        value: this.state[which],
        disabled: this.state.busy || this.run !== null,
        onchange: (event) => this.setDay(which, event.target.value)
      })
    );
  }

  /** Return the panel restating the window.
   *
   * For a new run, shows the window and its exclusive end. **Collecting
   * again does not send a window**, so this shows only the run's window
   * and why it cannot change.
   *
   * @returns {HTMLElement} The panel.
   */
  summary() {
    const { first, last } = this.state;
    const days = spanDays(first, last);
    const replacing = this.run !== null;

    return el(
      'div',
      { class: 'drawer-summary' },
      this.valid()
        ? null
        : el(
          'span',
          { class: 'drawer-bad', role: 'alert' },
          icon('warning-circle'),
          el('span', { text: DAYS_NEEDED })
        ),
      this.valid()
        ? el(
          'span',
          { class: 'drawer-summary-window' },
          icon('calendar-check'),
          el('span', {
            text: `${longDay(first)} to ${longDay(last)} · ${days} `
              + `day${days === 1 ? '' : 's'}, last day included`
          })
        )
        : null,
      this.valid() && !replacing
        ? el('span', {
          class: 'mono muted drawer-summary-sent',
          text: `start=${first}  end=${dayAfter(last)}`
        })
        : null,
      replacing
        ? el('span', {
          class: 'muted micro drawer-summary-note',
          text: THE_RUNS_OWN_WINDOW
        })
        : null
    );
  }

  /** Return the notes about what the search picks up.
   *
   * @returns {HTMLElement} The notes.
   */
  notes() {
    const calendar = this.config.calendars.find(
      (each) => each.key === this.state.calendar
    );

    if (calendar === undefined) {
      return el('div', { class: 'drawer-notes' });
    }

    return el(
      'div',
      { class: 'drawer-notes' },
      windowNotes(this.config.excludedTitleTerms).map(
        ([glyph, words]) => el(
          'span',
          { class: 'drawer-note' },
          icon(glyph),
          el('span', { class: 'muted', text: words })
        )
      )
    );
  }

  /** Return the two buttons.
   *
   * @returns {HTMLElement} The actions.
   */
  actions() {
    return el(
      'div',
      { class: 'drawer-actions' },
      el(
        'button',
        {
          type: 'button',
          class: 'btn btn-primary drawer-collect',
          /* Disable the button during a request, so that a double click
           * does not create two runs. */
          disabled: this.state.busy || !this.valid(),
          onclick: () => this.start()
        },
        icon(this.state.busy ? 'circle-notch' : 'download-simple'),
        this.run === null ? 'Collect events' : 'Collect again'
      ),
      el(
        'button',
        {
          type: 'button',
          class: 'btn btn-secondary',
          disabled: this.state.busy,
          onclick: () => this.leave()
        },
        'Cancel'
      )
    );
  }

  /** Draw the whole drawer.
   *
   * @returns {void}
   */
  draw() {
    const changes = this.changes();
    const { failure } = this.state;

    /* Use `fill`, because `replaceChildren` shows null as text. */
    fill(
      this.panel,
      el(
        'div',
        { class: 'drawer-head' },
        el(
          'div',
          { class: 'drawer-head-words' },
          el('h2', { class: 'drawer-title', text: TITLE }),
          el('span', { class: 'muted meta', text: LEDE })
        ),
        el(
          'button',
          {
            type: 'button',
            class: 'btn btn-ghost btn-icon',
            'aria-label': 'Close',
            disabled: this.state.busy,
            onclick: () => this.leave()
          },
          icon('x')
        )
      ),
      this.calendarField(),
      this.presetField(),
      el(
        'div',
        { class: 'drawer-days' },
        this.dayField('first', 'First day'),
        this.dayField('last', 'Last day')
      ),
      el(
        'span',
        { class: 'drawer-zone' },
        icon('globe-hemisphere-west'),
        el('span', {
          class: 'muted',
          text: zoneNote(this.config.timezone)
        })
      ),
      this.summary(),
      this.notes(),
      this.run === null
        ? null
        : el(
          'div',
          { class: 'drawer-replace' },
          icon('warning-circle'),
          el('span', { text: replaceWarning(changes) })
        ),
      failure === null
        ? null
        : el(
          'div',
          { class: 'drawer-failure', role: 'alert' },
          icon('warning-circle'),
          el(
            'span',
            {},
            el('span', { text: failure.detail }),
            failure.reference
              ? el(
                'span',
                { class: 'drawer-failure-reference muted micro' },
                'Reference ID ',
                el('span', { class: 'mono', text: failure.reference })
              )
              : null
          )
        ),
      this.actions()
    );
  }
}
