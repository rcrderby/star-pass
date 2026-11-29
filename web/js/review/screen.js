/* The review screen, with a run's events and banners.
 *
 * The state includes the tab, search, filters, closed groups,
 * selection, and whether the change log is open. Other data is from the
 * API.
 *
 * Changes to this state redraw the body and not the header, so that an
 * open panel in the header stays open.
 *
 * **Each edit is one request, and the screen is redrawn from its
 * response.** Controls are disabled during a request, because two edits
 * at the same time could conflict.
 */

import {
  addEvent,
  ApiError,
  editEvents,
  idempotencyKey,
  listRevisions,
  listSentShifts,
  listUncollected,
  listUnmatchedTitles,
  recordUnmatchedTitle,
  revertRevision,
  sealRevision
} from '../api.js';
import { el, fill, icon } from '../dom.js';
import { anyPopoverOpen, closeAnyPopover } from '../popover.js';
import { changeLogPanel, changesNow } from './changelog.js';
import { refusalNotice } from '../refusal.js';
import { FILTER_SELECTS, reviewBanners, RUN_FAILED } from './banners.js';
import { metaText, reviewHeader } from './header.js';
import { reviewTable } from './table.js';
import { selectionToolbar, undoable } from './selection.js';
import { sentView } from './sent.js';
import { notedKey, uncollectedView } from './uncollected.js';

/* The text above the table, which depends on whether any role has an
 * offset. */
const TIMES_MATCH = (
  'Shift times match League Calendar times. Edit shift opportunities, '
  + 'start and end times, or available slots; changes save as you '
  + 'make them.'
);
const TIMES_OFFSET = (
  'Shift times are set deliberately earlier or later than the League '
  + 'Calendar times, by the amount each opportunity calls for. The '
  + 'note under each time says what that opportunity\'s setting is, '
  + 'and it stays put when you edit a time. Changes save as you make '
  + 'them.'
);

/* Shown instead of the editing hint when the run has sent shifts. */
const LOCKED = (
  'This run sent shifts to Amplify, so its events cannot be changed. '
  + 'The Sent tab lists the shifts Amplify was given. The change log '
  + 'lists what was changed before the send.'
);

/* The message when the table is wider than the window. */
const WIDER_THAN_WINDOW = (
  'The table is wider than the window. Scroll sideways for length and '
  + 'slots.'
);

/* The message when the search or filters hide every event. */
const NOTHING_MATCHES = (
  'No event in this run matches what you are looking for.'
);

/* The message when the run has no events. */
const HOLDS_NOTHING = (
  'This run has no events. Events excluded from this collection are in '
  + 'the "Not Collected" tab.'
);

/* The label of the select-all button, which selects only the events
 * that are shown. */
const SELECT_ALL = 'Select all shown';

/* On the control that puts the table back to the whole run. */
const CLEAR_FILTERS = 'Clear filters';

/* The names of the tabs. 'main.js' uses them to find each tab's
 * address. */
export const SHIFTS_VIEW = 'shifts';
export const UNCOLLECTED_VIEW = 'uncollected';
export const SENT_VIEW = 'sent';

/* The messages for actions that failed. */
const NOT_CHANGED = 'That change was not made.';
const NOT_NOTED = 'That title was not noted.';
const NOT_READ = 'What this run left out could not be read.';
const NOT_READ_SENT = 'What this run sent could not be read.';
const NOT_SEALED = 'That revision was not saved.';
const NOT_REVERTED = 'This run was not taken back.';

/* The messages while a tab's data loads. */
const READING = 'Reading what this run left out';
const READING_SENT = 'Reading what this run sent';

/* The label of the retry button. */
const TRY_AGAIN = 'Try again';

/** Return whether there is a search or a filter.
 *
 * **Include the search**, because clearing the filters also clears it.
 *
 * @param {Object} state The screen's state.
 * @returns {boolean} Whether there is a search or a filter.
 */
function narrowed(state) {
  return (
    state.search.trim() !== ''
    || Object.keys(FILTER_SELECTS).some((name) => state.filters[name])
  );
}

/** Return the events a filter and a search leave showing.
 *
 * @param {Array<Object>} events Every event in the revision.
 * @param {Object} state The screen's state.
 * @returns {Array<Object>} What to draw.
 */
function showing(events, state) {
  const wanted = state.search.trim().toLowerCase();

  return events.filter((event) => {
    const hidden = Object.keys(FILTER_SELECTS).some(
      (name) => state.filters[name] && !FILTER_SELECTS[name](event)
    );

    if (hidden) {
      return false;
    }

    return wanted === '' || event.title.toLowerCase().includes(wanted);
  });
}

/** Turn off filters that have no events.
 *
 * **A filter can be turned off only from its banner**, which is hidden
 * when no events match. Otherwise, the table would be empty and the
 * user could not turn off the filter.
 *
 * @param {Object} state The screen's state.
 * @returns {void}
 */
function releaseEmptyFilters(state) {
  for (const name of Object.keys(FILTER_SELECTS)) {
    if (state.filters[name] && !state.events.some(FILTER_SELECTS[name])) {
      state.filters[name] = false;
    }
  }
}

/** Return the message to show when the table is empty.
 *
 * The message depends on whether the run has events. A run whose
 * collection failed has a banner, so it does not need a message here.
 *
 * @param {Object} state The screen's state.
 * @returns {HTMLElement|string} The message, or an empty string.
 */
function insteadOfTable(state) {
  if (state.events.length > 0) {
    return el('p', { class: 'muted meta', text: NOTHING_MATCHES });
  }

  if (state.run.status === RUN_FAILED) {
    return '';
  }

  return el('p', { class: 'muted meta', text: HOLDS_NOTHING });
}

/** Return the toolbar above the table.
 *
 * @param {Object} state The screen's state.
 * @param {number} shown How many events survive the filters.
 * @param {Object} handlers The event handlers.
 * @returns {HTMLElement} The toolbar.
 */
function toolbar(state, shown, handlers) {
  const total = state.events.length;
  const changes = changesNow(state.run);
  const search = el('input', {
    class: 'input search-field',
    type: 'search',
    value: state.search,
    placeholder: 'Search calendar event names',
    'aria-label': 'Search calendar event names',
    oninput: (event) => handlers.onSearch(event.target.value)
  });

  return el(
    'div',
    { class: 'toolbar card elev-sm' },

    /* Select-all is only for a run that may be changed. */
    state.run.mayChange === false ? null : el(
      'button',
      {
        type: 'button',
        class: 'select-all',
        role: 'checkbox',
        'aria-checked': String(handlers.allShown),

        /* Disable this during an edit, which can change the selection,
         * and when no events are shown. */
        disabled: state.busy || shown === 0,
        onclick: handlers.onToggleAll
      },

      /* Screen readers use the button's text, so hide the checkbox from
       * them. */
      el('span', {
        class: handlers.allShown ? 'checkbox checkbox-on' : 'checkbox',
        'aria-hidden': 'true'
      }),
      el('span', { text: SELECT_ALL })
    ),
    el(
      'span',
      { class: 'search-wrap' },
      icon('magnifying-glass'),
      search
    ),
    shown !== total
      ? el('span', {
        class: 'muted meta',
        text: `Showing ${shown} of ${total}`
      })
      : null,
    el(
      'span',
      { class: 'toolbar-right' },

      /* Always show this button, so that the others do not move. */
      el(
        'button',
        {
          type: 'button',
          class: 'btn btn-ghost',
          disabled: !narrowed(state),
          onclick: handlers.onClearFilters
        },
        icon('x'),
        CLEAR_FILTERS
      ),
      el(
        'span',
        { class: 'tag tag-neutral' },
        icon('note-pencil'),
        `${changes} change${changes === 1 ? '' : 's'}`
      ),
      el(
        'button',
        {
          type: 'button',
          class: 'btn btn-ghost',
          'aria-pressed': String(state.showLog),
          onclick: handlers.onToggleLog
        },
        'Change log'
      )
    )
  );
}

/**
 * One run on screen, and the client-only state of looking at it.
 */
export class ReviewScreen {
  /** Save the data and set up the screen.
   *
   * @param {Object} answers Data from the API.
   * @param {Array<Object>} answers.runs All runs.
   * @param {Object} answers.run The run, with all of its details.
   * @param {Array<Object>} answers.revisions The run's revisions.
   * @param {Object} answers.config The configuration, which has the
   *     calendar's categories.
   * @param {string} [answers.view] The tab to show. Defaults to the
   *     run's events.
   * @param {Object} handlers What the screen's exits do.
   * @param {Function} handlers.onView Changes the address to a tab's
   *     address. Do not change tabs in another way.
   * @param {Function} handlers.onCollectNew Opens the drawer to collect
   *     a new run.
   * @param {Function} handlers.onSeeInterrupted Opens the run's
   *     interrupted job.
   * @param {Function} handlers.onCollectAgain Opens the drawer to
   *     collect this run again.
   */
  constructor(
    { runs, run, revisions, config, view = SHIFTS_VIEW },
    handlers = {}
  ) {
    this.state = {
      runs,
      run,
      revisions,
      config,
      events: run.events,
      view,
      search: '',
      filters: { blocking: false, fuzzy: false, repeated: false },
      collapsed: new Set(),
      selection: new Set(),
      showLog: false,
      busy: false,
      refusal: null,

      /* The Not Collected tab's data, read when the tab first opens. */
      uncollected: null,
      noted: null,
      notedKeys: new Set(),
      reading: false,

      /* The Sent tab's shifts, read when the tab first opens. */
      sent: null,
      readingSent: false
    };

    this.handlers = handlers;
    this.element = el('div', { class: 'review' });
    this.body = el('div', { class: 'review-body' });

    this.draw();

    /* Measure the layout when the size of either element changes. This
     * can happen without a redraw. */
    this.sizes = new ResizeObserver(() => this.measure());
    this.sizes.observe(this.element);
    this.sizes.observe(this.body);

    /* Measure the layout in the first frame after the screen is on the
     * page. */
    requestAnimationFrame(() => this.measure());

    /* Load the data for the first tab. 'setView' does this only when
     * the tab changes. */
    if (this.state.view === UNCOLLECTED_VIEW) {
      this.loadUncollected();
    }

    if (this.state.view === SENT_VIEW) {
      this.loadSent();
    }
  }

  /** Return the table's data and event handlers.
   *
   * Create this once for each redraw, and not for each row.
   *
   * @returns {Object} The context.
   */
  context() {
    const { run, config } = this.state;
    const calendar = config.calendars.find(
      (each) => each.key === run.calendar
    );
    const categories = calendar ? calendar.categories : [];
    const opportunities = new Map(
      run.opportunities.map((each) => [each.needId, each])
    );

    return {
      categories,
      calendarNotes: Boolean(calendar && calendar.notes),
      categoriesByKey: new Map(
        categories.map((each) => [each.key, each])
      ),
      opportunities,
      byId: new Map(run.events.map((each) => [each.id, each])),
      collapsed: this.state.collapsed,
      selection: this.state.selection,
      busy: this.state.busy,

      /* Whether the rows are read-only. */
      locked: run.mayChange === false,
      onToggleDay: (day) => this.toggleDay(day),
      onToggleSelected: (eventId) => this.toggleSelected(eventId),
      /* Send all of the operations in one request, so that they all
       * succeed or all fail. Each one has its own change log entry. */
      onEdit: (operation) => this.edit([].concat(operation)),

      /* Use the role's offsets, and not the opportunity's. All of an
       * event's roles have the same offsets, so use the first one. */
      offsetOf: (event) => {
        const first = event.roles[0];

        return {
          start: first ? first.offsetStart : 0,
          end: first ? first.offsetEnd : 0
        };
      }
    };
  }

  /** Redraw whichever tab is showing, leaving the header alone.
   *
   * @returns {void}
   */
  redraw() {
    if (this.state.view === UNCOLLECTED_VIEW) {
      this.drawUncollected();

      return;
    }

    if (this.state.view === SENT_VIEW) {
      this.drawSent();

      return;
    }

    this.drawShifts();
  }

  /** Redraw the run's own rows.
   *
   * @returns {void}
   */
  drawShifts() {
    /* Do this before using the filters, because a filter with no events
     * would hide every row. */
    releaseEmptyFilters(this.state);

    const context = this.context();
    const shown = showing(this.state.events, this.state);
    const anyOffset = this.state.events.some(
      (event) => event.roles.some(
        (role) => role.offsetStart || role.offsetEnd
      )
    );

    const chosen = [...this.state.selection];
    const allShown = shown.length > 0
      && shown.every((event) => this.state.selection.has(event.id));

    /* The number of selected events that are hidden. Actions change
     * these events too, so show this number to the user. */
    const hidden = chosen.length - shown.filter(
      (event) => this.state.selection.has(event.id)
    ).length;

    const handlers = {
      allShown,
      onSearch: (text) => {
        this.state.search = text;
        this.focusSearch = true;
        this.redraw();
      },
      onToggleLog: () => {
        this.state.showLog = !this.state.showLog;
        this.redraw();
      },
      onClearFilters: () => {
        /* Use 'FILTER_SELECTS', so that this includes any new filters. */
        for (const name of Object.keys(FILTER_SELECTS)) {
          this.state.filters[name] = false;
        }

        this.state.search = '';
        this.redraw();
      },
      onToggleBlocking: () => {
        this.state.filters.blocking = !this.state.filters.blocking;
        this.redraw();
      },
      onToggleFuzzy: () => {
        this.state.filters.fuzzy = !this.state.filters.fuzzy;
        this.redraw();
      },
      onToggleRepeated: () => {
        this.state.filters.repeated = !this.state.filters.repeated;
        this.redraw();
      },
      onToggleAll: () => {
        /* Select only the events that are shown. */
        this.state.selection = allShown
          ? new Set()
          : new Set(shown.map((event) => event.id));

        this.redraw();
      },
      onSeeInterrupted: () => this.handlers.onSeeInterrupted(),
      onSeeSent: () => this.handlers.onView(SENT_VIEW)
    };

    /* Send one operation for all of the selected events. It has one
     * change log entry. */
    const bulk = {
      onSetCategory: (category) => this.edit([
        { op: 'set_category', eventIds: chosen, category }
      ]),
      onNudge: (minutes) => this.edit([
        { op: 'nudge', eventIds: chosen, minutes }
      ]),
      onSetSlots: (needId, slots) => this.edit([
        { op: 'set_slots', eventIds: chosen, needId, slots }
      ]),
      onResetSlots: () => this.edit([
        { op: 'reset_slots', eventIds: chosen }
      ]),

      /* Include only the events that an undo would change, so that the
       * change log does not include others. */
      onUndo: () => this.edit([
        { op: 'undo', eventIds: undoable(this.state) }
      ]),
      onRemove: () => this.edit([
        { op: 'remove', eventIds: chosen }
      ]),
      onClear: () => this.clearSelection()
    };

    this.body.replaceChildren(
      ...reviewBanners(this.state, handlers),
      this.state.refusal === null
        ? ''
        : refusalNotice(this.state.refusal),
      toolbar(this.state, shown.length, handlers),
      this.state.selection.size > 0 && !context.locked
        ? selectionToolbar(this.state, context, bulk, hidden)
        : '',
      el('p', {
        class: 'table-hint muted note',
        text: context.locked
          ? LOCKED
          : (anyOffset ? TIMES_OFFSET : TIMES_MATCH)
      }),
      el(
        'p',
        { class: 'table-hint table-hint-width muted note', hidden: true },
        icon('arrows-horizontal'),
        el('span', { text: WIDER_THAN_WINDOW })
      ),
      shown.length === 0
        ? insteadOfTable(this.state)
        : el(
          'div',
          { class: 'table-scroll' },
          reviewTable(shown, context)
        )
    );

    /* The change log is beside the table, and does not scroll with it. */
    this.panel.replaceChildren(
      this.state.showLog
        ? changeLogPanel(this.state, context, handlers.onToggleLog)
        : ''
    );

    /* Keep the focus in the search field while the user types. Do not
     * move the focus to it for other changes, because that would also
     * scroll the page.
     */
    if (this.focusSearch) {
      const field = this.body.querySelector('.search-field');

      if (field !== null) {
        field.focus();
        field.setSelectionRange(field.value.length, field.value.length);
      }
    }

    this.focusSearch = false;
    this.measureTableWidth();
  }

  /** Measure the layout, and update the screen.
   *
   * @returns {void}
   */
  measure() {
    this.measureTableWidth();
    this.measureHeaderTravel();
  }

  /** Say how far the header may scroll before its actions stay put.
   *
   * Everything above the header's last row scrolls off the screen. Two
   * CSS properties have the position of that row and the space for the
   * change log.
   *
   * Set these on the screen, because the change log is not inside the
   * header.
   *
   * @returns {void}
   */
  measureHeaderTravel() {
    const header = this.headerElement;

    if (header === undefined || header === null) {
      return;
    }

    const stays = header.querySelector('.run-header-actions');
    const box = header.getBoundingClientRect();

    /* An element that is not on the page has a height of 0. Do not use
     * this value. Measure the layout again later. */
    if (stays === null || box.height === 0) {
      return;
    }

    const away = Math.max(
      0,
      Math.round(stays.getBoundingClientRect().top - box.top)
    );

    this.element.style.setProperty('--run-header-away', `${away}px`);
    this.element.style.setProperty(
      '--run-header-strip',
      `${Math.max(0, Math.round(box.height) - away)}px`
    );
  }

  /** Show a message only if the table is wider than the window.
   *
   * Measure this after each redraw. It depends on the sizes of the
   * window and the change log. Do not show the message without a table.
   *
   * @returns {void}
   */
  measureTableWidth() {
    const hint = this.body.querySelector('.table-hint-width');

    if (hint === null) {
      return;
    }

    const scroll = this.body.querySelector('.table-scroll');

    hint.hidden = (
      scroll === null || scroll.scrollWidth <= scroll.clientWidth
    );
  }

  /** Draw the Not collected tab, and read it if it has not been read.
   *
   * Never show the loading message and an error together.
   *
   * @returns {void}
   */
  drawUncollected() {
    const { reading, uncollected, noted } = this.state;
    const readable = uncollected !== null && noted !== null;

    fill(
      this.body,
      ...this.readingParts({
        reading,
        readable,
        words: READING,
        onRetry: () => this.loadUncollected()
      }),
      readable
        ? uncollectedView(this.state, {
          onAdd: (eventId) => this.addFromWindow(eventId),
          onNote: (title) => this.noteTitle(title)
        })
        : null
    );

    /* Close the change log, because its button is on the other tab. */
    this.panel.replaceChildren();
  }

  /** Return a tab's refusal, loading message, and retry button.
   *
   * The loading message and the retry button never show together.
   *
   * @param {Object} read The state of the request.
   * @param {boolean} read.reading Whether the request is in progress.
   * @param {boolean} read.readable Whether the data has loaded.
   * @param {string} read.words The loading message.
   * @param {Function} read.onRetry What the retry button does.
   * @returns {Array<HTMLElement|null>} The three parts, each null when
   *     it does not apply.
   */
  readingParts({ reading, readable, words, onRetry }) {
    const { refusal } = this.state;

    return [
      refusal === null ? null : refusalNotice(refusal),
      reading
        ? el(
          'p',
          { class: 'reading muted meta' },
          icon('circle-notch'),
          el('span', { text: words })
        )
        : null,
      readable || reading
        ? null
        : el(
          'button',
          {
            type: 'button',
            class: 'btn btn-secondary self-start',
            onclick: onRetry
          },
          icon('arrows-clockwise'),
          TRY_AGAIN
        )
    ];
  }

  /** Draw the Sent tab.
   *
   * @returns {void}
   */
  drawSent() {
    const { readingSent, sent } = this.state;

    fill(
      this.body,
      ...this.readingParts({
        reading: readingSent,
        readable: sent !== null,
        words: READING_SENT,
        onRetry: () => this.loadSent()
      }),
      sent === null ? null : sentView(this.state)
    );

    /* The change log does not show on this tab. */
    this.panel.replaceChildren();
  }

  /** Read the Sent tab's shifts.
   *
   * @returns {Promise<void>} Resolves after the tab displays.
   */
  async loadSent() {
    if (this.state.readingSent) {
      return;
    }

    this.state.readingSent = true;
    this.state.refusal = null;
    this.redraw();

    try {
      this.state.sent = await listSentShifts(this.state.run.id);
    } catch (error) {
      this.refused(error, NOT_READ_SENT);
    } finally {
      this.state.readingSent = false;
      this.redraw();
    }
  }

  /** Return the header, built against what the screen now shows.
   *
   * @returns {HTMLElement} The header.
   */
  buildHeader() {
    return reviewHeader(this.state, {
      onOpenRun: (runId) => {
        closeAnyPopover();
        this.handlers.onOpenRun(runId);
      },
      /* Change the address, so that each tab is in the history.
       * 'setView' then changes the tab on this screen, and keeps the
       * table's state. */
      onView: (view) => this.handlers.onView(view),
      onSeal: () => this.seal(),
      onRevert: (number) => this.revertTo(number),
      onCollectNew: () => {
        closeAnyPopover();

        /* Move the focus to the run picker, because its panel's button
         * is no longer on the page. The drawer returns the focus to the
         * picker when it closes. 'Collect again' does not need this. */
        const picker = this.headerElement.querySelector('.run-picker');

        if (picker !== null) {
          picker.focus();
        }

        this.handlers.onCollectNew();
      },
      onCollectAgain: () => {
        closeAnyPopover();
        this.handlers.onCollectAgain();
      },
      onPreview: () => this.handlers.onPreview()
    });
  }

  /** Put the header back, built against what the screen now shows.
   *
   * Call this only when the tab or the revisions change. Redrawing the
   * header closes any open panel in it.
   *
   * @returns {void}
   */
  renderHeader() {
    const header = this.buildHeader();

    this.headerElement.replaceWith(header);
    this.headerElement = header;
    this.measureHeaderTravel();
  }

  /** Put the line under the run label back in step with the rows.
   *
   * Update this text after an edit changes the number of events or
   * shifts. Do not redraw the header, because that would close any open
   * panel in it.
   *
   * @returns {void}
   */
  renderMeta() {
    const line = this.headerElement.querySelector('.run-meta');

    if (line !== null) {
      line.textContent = metaText(this.state.run);
    }
  }

  /** Show one of the two tabs.
   *
   * Redraws the header to show the selected tab.
   *
   * @param {string} view Which tab.
   * @returns {void}
   */
  setView(view) {
    if (view === this.state.view) {
      return;
    }

    this.state.view = view;

    /* A refusal is about the tab it happened on. */
    this.state.refusal = null;

    this.renderHeader();
    this.redraw();

    if (view === UNCOLLECTED_VIEW && this.state.uncollected === null) {
      this.loadUncollected();
    }

    if (view === SENT_VIEW && this.state.sent === null) {
      this.loadSent();
    }
  }

  /** Draw the whole screen.
   *
   * @returns {void}
   */
  draw() {
    this.panel = el('div', { class: 'review-panel' });
    this.focusSearch = false;
    this.headerElement = this.buildHeader();

    this.element.replaceChildren(
      this.headerElement,
      el('div', { class: 'review-with-panel' }, this.body, this.panel)
    );

    /* Clear the selection only if no panel is open, because Escape must
     * close an open panel first. */
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && !anyPopoverOpen()) {
        this.clearSelection();
      }
    });

    this.redraw();
  }

  /** Send an edit, and redraw the screen from its response.
   *
   * Create a new key for each edit, and never reuse it for another
   * edit. Reuse a key only to retry the same request.
   *
   * @param {Array<Object>} operations What to do, in order.
   * @returns {Promise<void>} When the screen has redrawn.
   */
  async edit(operations) {
    if (this.state.busy) {
      return;
    }

    this.state.busy = true;
    this.state.refusal = null;
    this.redraw();

    try {
      const answer = await editEvents(
        this.state.run.id,
        operations,
        idempotencyKey()
      );

      /* Replace all of the events, and do not merge them. */
      this.state.run.events = answer.events;
      this.state.events = answer.events;
      this.state.run.log = [...this.state.run.log, ...answer.log];

      /* An event the edit removed cannot stay selected. */
      const alive = new Set(answer.events.map((each) => each.id));

      this.state.selection = new Set(
        [...this.state.selection].filter((id) => alive.has(id))
      );
    } catch (error) {
      this.refused(error, NOT_CHANGED);
    } finally {
      this.state.busy = false;
      this.renderMeta();
      this.redraw();
    }
  }

  /** Seal the current revision.
   *
   * Reads the list of revisions again, because the sealed revision is
   * no longer the current one.
   *
   * @returns {Promise<void>} When the header has redrawn.
   */
  async seal() {
    if (this.state.busy) {
      return;
    }

    closeAnyPopover();
    this.state.busy = true;
    this.state.refusal = null;
    this.redraw();

    try {
      const opened = await sealRevision(
        this.state.run.id,
        idempotencyKey()
      );

      /* The new revision has the same events and IDs, so the rows do
       * not change. Its change count starts at 0. */
      this.state.run.currentRevision = opened.number;
      this.state.revisions = await listRevisions(this.state.run.id);
    } catch (error) {
      this.refused(error, NOT_SEALED);
    } finally {
      this.state.busy = false;
      this.renderHeader();
      this.redraw();
    }
  }

  /** Revert the run to an earlier revision.
   *
   * Adds one revision, and does not change the others.
   *
   * @param {number} number Which revision to go back to.
   * @returns {Promise<void>} When the screen has redrawn.
   */
  async revertTo(number) {
    if (this.state.busy) {
      return;
    }

    closeAnyPopover();
    this.state.busy = true;
    this.state.refusal = null;
    this.redraw();

    try {
      const run = await revertRevision(
        this.state.run.id,
        number,
        idempotencyKey()
      );

      /* Replace the run and clear the selection, because any of the
       * events may have changed. */
      this.state.run = run;
      this.state.events = run.events;
      this.state.selection = new Set();
      this.state.revisions = await listRevisions(run.id);
      this.forgetUncollected();
    } catch (error) {
      this.refused(error, NOT_REVERTED);
    } finally {
      this.state.busy = false;
      this.renderHeader();
      this.redraw();

      /* Load the tab's data after the redraw, so that the loading
       * message is shown. */
      if (
        this.state.view === UNCOLLECTED_VIEW
        && this.state.uncollected === null
      ) {
        this.loadUncollected();
      }
    }
  }

  /** Clear the Not Collected tab's data, so that it is loaded again.
   *
   * Reverting to revision 1 can make events addable again. Use
   * `addable` from the API, and load the events and the unmatched
   * titles together.
   *
   * @returns {void}
   */
  forgetUncollected() {
    this.state.uncollected = null;
    this.state.noted = null;
    this.state.notedKeys = new Set();
  }

  /** Remember why a call was refused, in the shape the notice reads.
   *
   * Uses the service's reason, if there is one. Logs any other error,
   * and shows a message for it.
   *
   * @param {Error} error What came back.
   * @param {string} said The action that failed, as a sentence.
   * @returns {void}
   */
  refused(error, said) {
    if (!(error instanceof ApiError)) {
      console.error(error);
    }

    this.state.refusal = {
      said,
      failure: error instanceof ApiError
        ? error
        : new ApiError({
          status: 0,
          detail: String(error.message || error)
        })
    };
  }

  /** Save the unmatched titles and their keys.
   *
   * Each key has the calendar and the title, because each calendar has
   * its own categories.
   *
   * @param {Array<Object>} noted The entries, newest sighting first.
   * @returns {void}
   */
  rememberNoted(noted) {
    this.state.noted = noted;
    this.state.notedKeys = new Set(
      noted.map((entry) => notedKey(entry.calendar, entry.title))
    );
  }

  /** Load the uncollected events and the unmatched titles.
   *
   * Sends both requests at the same time, so that their results are
   * consistent.
   *
   * @returns {Promise<void>} Resolves after the tab displays.
   */
  async loadUncollected() {
    if (this.state.reading) {
      return;
    }

    this.state.reading = true;
    this.state.refusal = null;
    this.redraw();

    try {
      const [uncollected, noted] = await Promise.all([
        listUncollected(this.state.run.id),
        listUnmatchedTitles()
      ]);

      this.state.uncollected = uncollected;
      this.rememberNoted(noted);
    } catch (error) {
      this.refused(error, NOT_READ);
    } finally {
      this.state.reading = false;
      this.redraw();
    }
  }

  /** Pull one event the search missed into the run.
   *
   * Does not need a key, because an event that is already in the
   * revision is refused.
   *
   * @param {string} eventId Which uncollected entry to pull in.
   * @returns {Promise<void>} Resolves after the tab displays.
   */
  async addFromWindow(eventId) {
    if (this.state.busy) {
      return;
    }

    this.state.busy = true;
    this.state.refusal = null;
    this.redraw();

    try {
      const answer = await addEvent(this.state.run.id, eventId);

      this.state.run.events = answer.events;
      this.state.events = answer.events;
      this.state.run.log = [...this.state.run.log, ...answer.log];

      /* Read the list again, because the API sets `addable`. Do not
       * remove the event from the list. Reverting to revision 1 makes
       * it addable again. */
      this.state.uncollected = await listUncollected(this.state.run.id);
    } catch (error) {
      this.refused(error, NOT_CHANGED);
    } finally {
      this.state.busy = false;
      this.renderMeta();
      this.redraw();
    }
  }

  /** Record one title the data model did not match.
   *
   * Does not need a key, because a run records each title once.
   *
   * @param {string} title The title, as the calendar gave it.
   * @returns {Promise<void>} Resolves after the tab displays.
   */
  async noteTitle(title) {
    if (this.state.busy) {
      return;
    }

    this.state.busy = true;
    this.state.refusal = null;
    this.redraw();

    try {
      const entry = await recordUnmatchedTitle(
        this.state.run.calendar,
        title,
        this.state.run.id
      );

      /* Replace the title's entry, and put it first. The list is
       * ordered by the latest sighting. */
      const key = notedKey(entry.calendar, entry.title);

      this.rememberNoted([
        entry,
        ...this.state.noted.filter(
          (each) => notedKey(each.calendar, each.title) !== key
        )
      ]);
    } catch (error) {
      this.refused(error, NOT_NOTED);
    } finally {
      this.state.busy = false;
      this.redraw();
    }
  }

  /** Add an event to the selection, or remove it.
   *
   * @param {string} eventId Which event.
   * @returns {void}
   */
  toggleSelected(eventId) {
    if (this.state.selection.has(eventId)) {
      this.state.selection.delete(eventId);
    } else {
      this.state.selection.add(eventId);
    }

    this.redraw();
  }

  /** Empty the selection.
   *
   * @returns {void}
   */
  clearSelection() {
    if (this.state.selection.size > 0) {
      this.state.selection = new Set();
      this.redraw();
    }
  }

  /** Collapse a day's group, or open it again.
   *
   * @param {string} day Which day.
   * @returns {void}
   */
  toggleDay(day) {
    if (this.state.collapsed.has(day)) {
      this.state.collapsed.delete(day);
    } else {
      this.state.collapsed.add(day);
    }

    this.redraw();
  }
}
