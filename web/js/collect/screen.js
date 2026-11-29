/* A collection as it happens, and as it is picked back up.
 *
 * Shows the progress of a collection job. The job's events have all of
 * its data, so the user can leave this screen and come back.
 *
 * **A collection does not change Amplify**, so the user can leave
 * without confirming.
 *
 * **There is no Cancel button**, because the API cannot stop a job.
 *
 * A failed collection's run is still in the list, so 'Try again'
 * collects the *same run* again.
 */

import { ApiError, getRun, recollectRun } from '../api.js';
import { copyText } from '../clipboard.js';
import { el, fill, icon } from '../dom.js';
import { watchJob } from '../watching.js';
import {
  DONE,
  FAILED,
  RUNNING,
  STOPPED,
  freshSteps,
  stepList
} from './steps.js';

/* The kinds of job to show on this screen. Sends have their own screen. */
export const COLLECT_JOB = 'collect';
export const RECOLLECT_JOB = 'recollect';
export const COLLECT_JOBS = [COLLECT_JOB, RECOLLECT_JOB];

/* The statuses of a job that succeeded or was interrupted. */
const SUCCEEDED = 'succeeded';
const INTERRUPTED = 'interrupted';

/* The text below the heading. The text beside the buttons says that it
 * is safe to leave. */
const LEDE = 'This action sends no data to Amplify.';

/* The message for an interrupted collection, which has no reason. The
 * collection saves its results in one transaction, so nothing was
 * saved. The user can try again, and does not need to resume the job. */
const INTERRUPTED_STOPPED = (
  'The service stopped during event collection. Try collecting events '
  + 'from the same date range again.'
);

/* The message when the connection is lost. The browser reconnects and
 * receives the events it missed. */
const RECONNECTING = (
  'Lost touch with the service for a moment. Reconnecting; the '
  + 'collection itself is unaffected.'
);

/** Return the message for an error.
 *
 * @param {Error} error What went wrong.
 * @returns {string} The message. A message from the service is safe to
 *     show.
 */
function asDetail(error) {
  if (error instanceof ApiError) {
    return error.detail;
  }

  console.error(error);

  return String(error.message || error);
}

/** Return the heading.
 *
 * @param {Object} state The screen's state.
 * @returns {string} The heading.
 */
function heading(state) {
  if (state.running || state.failure === null) {
    /* CSS capitalizes the calendar's name, so it needs its own element. */
    return [
      state.running ? 'Collecting from the ' : 'Collected from the ',
      el('span', { class: 'collect-calendar', text: state.calendar }),
      ' Calendar'
    ];
  }

  return [
    state.interrupted
      ? 'The collection was interrupted'
      : 'The collection stopped'
  ];
}

/**
 * A collection, followed until it is over.
 */
export class CollectingScreen {
  /** Watch one collection.
   *
   * @param {Object} what What is being collected.
   * @param {Object} what.job The job doing it.
   * @param {string} [what.calendar] The calendar, if this page started
   *     the collection. Otherwise, it is read from the run.
   * @param {Object} handlers The screen's navigation handlers.
   * @param {Function} handlers.onLeave Opens the runs list. Do not open
   *     the run, because its active job would open this screen again.
   * @param {Function} handlers.onOpenRun Opens the run after the
   *     collection, or when the user leaves.
   */
  constructor({ job, calendar = '' }, handlers) {
    this.handlers = handlers;

    this.state = {
      job,
      calendar,
      steps: freshSteps(),
      running: true,
      interrupted: false,
      failure: null,
      busy: false,
      lost: false,
      copied: ''
    };

    this.element = el('div', { class: 'screen' });

    this.follow(job);

    if (calendar === '') {
      this.readCalendarName(job.runId);
    }
  }

  /** Read which calendar the run being collected is reading.
   *
   * Needed only if this page did not start the collection.
   *
   * @param {string} runId The run's ID.
   * @returns {Promise<void>} When the heading can say.
   */
  async readCalendarName(runId) {
    try {
      const run = await getRun(runId);

      this.state.calendar = run.calendar;
    } catch (error) {
      /* Continue without the calendar's name. */
      console.error(error);
    }

    this.draw();
  }

  /** Follow one job until it is over.
   *
   * @param {Object} job The job doing the collection.
   * @returns {void}
   */
  follow(job) {
    this.state.job = job;
    this.state.lost = false;
    this.state.running = true;

    this.source = watchJob(job, this);

    this.draw();
  }

  /** Say that the connection dropped.
   *
   * The collection did not fail. The browser reconnects and receives
   * the events it missed.
   *
   * @returns {void}
   */
  lost() {
    this.state.lost = true;
    this.draw();
  }

  /** Return the entry for one step.
   *
   * @param {string} step Which one.
   * @returns {Object|undefined} The step, or undefined if it is for
   *     another kind of job.
   */
  stepFor(step) {
    return this.state.steps.find((each) => each.step === step);
  }

  /** Handle an event from the job.
   *
   * @param {string} kind What happened.
   * @param {Object} payload The event's data.
   * @returns {void}
   */
  reported(kind, payload) {
    this.state.lost = false;

    if (kind === 'step_started') {
      const entry = this.stepFor(payload.step);

      if (entry !== undefined) {
        entry.state = RUNNING;
      }
    }

    if (kind === 'step_finished' || kind === 'step_failed') {
      /* These events do not include a step, so use the active step. */
      const running = this.state.steps.find(
        (each) => each.state === RUNNING
      );

      if (running !== undefined) {
        running.state = kind === 'step_finished' ? DONE : FAILED;
      }
    }

    this.draw();
  }

  /** Handle the last event from the job.
   *
   * If the job failed, the active step is the one that failed. Later
   * steps stay pending.
   *
   * @param {Object} ending The job's identifier, status and detail.
   * @returns {void}
   */
  finished(ending) {
    this.state.running = false;
    this.state.lost = false;
    this.state.interrupted = ending.status === INTERRUPTED;

    if (ending.status === SUCCEEDED) {
      /* 'draw' shows the button to open the run. */
      this.draw();

      return;
    }

    const reached = this.state.steps.find(
      (each) => each.state === RUNNING
    );

    if (reached !== undefined) {
      reached.state = this.state.interrupted ? STOPPED : FAILED;
    }

    this.state.failure = ending;
    this.draw();
  }

  /** Read the calendar into this run again.
   *
   * @returns {Promise<void>} Resolves when the screen is following the
   *     new job, or shows why it was refused.
   */
  async again() {
    this.state.busy = true;
    this.draw();

    try {
      const run = await getRun(this.state.job.runId);
      const changes = run.log.filter(
        (entry) => entry.revision === run.currentRevision
      ).length;
      const job = await recollectRun(run.id, changes);

      this.state.steps = freshSteps();
      this.state.failure = null;
      this.state.interrupted = false;
      this.state.busy = false;
      this.follow(job);
    } catch (error) {
      this.state.busy = false;
      this.state.failure = { detail: asDetail(error) };
      this.draw();
    }
  }

  /** Put a reference on the clipboard.
   *
   * @param {string} reference What to copy.
   * @returns {Promise<void>} When it has been copied.
   */
  async copy(reference) {
    if (await copyText(reference)) {
      this.state.copied = reference;
    }

    this.draw();
  }

  /** Stop following, without stopping the collection.
   *
   * @returns {void}
   */
  release() {
    if (this.source !== undefined && this.source !== null) {
      this.source.close();
      this.source = null;
    }
  }

  /** Return the strip naming the run.
   *
   * @returns {HTMLElement} The strip.
   */
  runStrip() {
    return el(
      'div',
      { class: 'collect-run' },
      el('span', { class: 'muted run-id-label', text: 'Run ID' }),
      el('span', { class: 'mono collect-run-id', text: this.state.job.runId })
    );
  }

  /** Return what a failed collection offers.
   *
   * @returns {HTMLElement} The failure.
   */
  failureCard() {
    const { failure, busy, copied } = this.state;

    return el(
      'div',
      { class: 'collect-failure', role: 'alert' },
      el(
        'span',
        { class: 'collect-failure-words' },
        icon('warning-circle'),
        el('span', {
          text: failure.detail
            || (this.state.interrupted
              ? INTERRUPTED_STOPPED
              : 'The collection failed.')
        })
      ),
      el(
        'div',
        { class: 'collect-failure-actions' },
        el(
          'button',
          {
            type: 'button',
            class: 'btn btn-primary',
            disabled: busy,
            onclick: () => this.again()
          },
          icon('arrow-clockwise'),
          'Try again'
        ),
        el(
          'button',
          {
            type: 'button',
            class: 'btn btn-secondary',
            disabled: busy,
            onclick: () => this.handlers.onOpenRun(this.state.job.runId)
          },
          'Back to the run'
        ),
        /* Use the job's ID as the reference, because it is in the
         * service's log. */
        el(
          'button',
          {
            type: 'button',
            class: 'btn btn-ghost',
            onclick: () => this.copy(this.state.job.id)
          },
          icon('copy'),
          copied === this.state.job.id ? 'Copied' : this.state.job.id
        )
      )
    );
  }

  /** Return what a running collection offers.
   *
   * @returns {HTMLElement} The actions.
   */
  runningActions() {
    return el(
      'div',
      { class: 'collect-actions' },
      el(
        'button',
        {
          type: 'button',
          class: 'btn btn-secondary',
          onclick: () => this.handlers.onLeave()
        },
        'Leave this running'
      )
    );
  }

  /** Return what a finished collection offers.
   *
   * @returns {HTMLElement} The actions.
   */
  collectedActions() {
    return el(
      'div',
      { class: 'collect-actions' },
      el(
        'button',
        {
          type: 'button',
          class: 'btn btn-primary',
          onclick: () => this.handlers.onOpenRun(this.state.job.runId)
        },
        icon('arrow-right'),
        'Review this run'
      )
    );
  }

  /** Draw the screen.
   *
   * @returns {void}
   */
  draw() {
    const { running, failure, lost, steps } = this.state;
    const collected = !running && failure === null;

    fill(
      this.element,
      el('h1', { class: 'screen-title' }, heading(this.state)),
      el('p', { class: 'muted collect-lede', text: LEDE }),
      this.runStrip(),
      lost
        ? el(
          'div',
          { class: 'collect-lost' },
          icon('warning-circle'),
          el('span', { text: RECONNECTING })
        )
        : null,
      stepList(steps),
      failure === null ? null : this.failureCard(),
      running ? this.runningActions() : null,
      collected ? this.collectedActions() : null
    );
  }
}
