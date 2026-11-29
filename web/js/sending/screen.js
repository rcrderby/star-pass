/* Preview, confirm, send: the three screens the run leaves by.
 *
 * Shows the preview, the confirmation dialog, and the send's progress.
 * They all use the same preview.
 *
 * **Use only data from the API.** Redraw the screen from each response,
 * and show a message if a request is refused.
 *
 * A send returns a job, and its event stream has the progress. The user
 * can leave this screen and come back.
 *
 * **Always confirm before sending, including for a retry or a resume.**
 * Load a new preview first, so that the user confirms the current
 * number of shifts.
 */

import {
  ApiError,
  getPreview,
  idempotencyKey,
  resumeJob,
  sendRun
} from '../api.js';
import { el, icon } from '../dom.js';
import { phrase } from '../phrases.js';
import { watchJob } from '../watching.js';
import { sendDialog } from './confirm.js';
import {
  checksCard,
  previewActions,
  previewTable,
  summaryLine
} from './preview.js';
import {
  DONE,
  FAILED,
  SENDING,
  UNKNOWN,
  WAITING,
  sendingScreen
} from './progress.js';

/* The kind of job to show on this screen. Collections have their own
 * screen. */
export const SEND_JOB = 'send';

/* The statuses of a job that succeeded or was interrupted. An
 * interrupted job is not a failed one. Some of its shifts may be in
 * Amplify. */
const SUCCEEDED = 'succeeded';
const INTERRUPTED = 'interrupted';

/* The step that starts an opportunity. Its subject is the need ID, and
 * it changes the row's state to sending. */
const READ_OPPORTUNITY = 'read_opportunity';

/* The message while the preview loads. This is slow, because it reads
 * every opportunity from Amplify. */
const READING = 'Reading what a send would create, and asking Amplify '
  + 'what it already has.';

/* The message when a retry or a resume has nothing to send. */
const RETRY_NOTHING = (
  'Amplify already has shifts for each line in this run.'
);

/** Return a row that is waiting.
 *
 * @param {string} needId The opportunity.
 * @param {string} title What it is called.
 * @returns {Object} The row.
 */
function waitingRow(needId, title) {
  return {
    needId,
    title,
    state: WAITING,
    created: 0,
    skipped: 0,
    detail: ''
  };
}

/**
 * The preview, the confirmation dialog, and the progress of a send.
 */
export class SendingScreen {
  /** Set up the screen.
   *
   * @param {Object} what What is being sent.
   * @param {Object} what.run The run, in full.
   * @param {Object} [what.job] The active send to show.
   * @param {Object} handlers The screen's navigation handlers.
   * @param {Function} handlers.onBack Return to the run.
   */
  constructor({ run, job = null }, handlers) {
    this.handlers = handlers;

    /* The run has the opportunities' titles, so a page that did not
     * start the send can show them. */
    this.titles = new Map(
      run.opportunities.map((each) => [each.needId, each.title])
    );

    this.state = {
      run,
      preview: null,
      reading: false,
      failure: null,
      notice: '',
      jobId: null,
      total: 0,
      rows: [],
      running: false,
      interrupted: false,
      /* The number of attempts in the stream. A resumed job's stream
       * includes its earlier attempts. */
      attempts: 0,
      lost: false,
      copied: ''
    };

    this.element = el('div', { class: 'screen' });

    if (job === null) {
      this.read();
    } else {
      this.attach(job);
    }
  }

  /** Load the preview and show it.
   *
   * @returns {Promise<void>} Resolves after the screen displays.
   */
  async read() {
    this.state.reading = true;
    this.state.failure = null;
    this.draw();

    try {
      this.state.preview = await getPreview(this.state.run.id);
    } catch (error) {
      this.state.failure = this.asApiError(error);
    } finally {
      this.state.reading = false;
      this.draw();
    }
  }

  /** Return an error as a screen can show one.
   *
   * @param {Error} error What went wrong.
   * @returns {ApiError} The failure, shaped for a screen.
   */
  asApiError(error) {
    if (error instanceof ApiError) {
      return error;
    }

    console.error(error);

    return new ApiError({
      status: 0,
      detail: String(error.message || error)
    });
  }

  /** Open the confirmation over the preview.
   *
   * @returns {void}
   */
  confirm() {
    const dialog = sendDialog(
      { run: this.state.run, preview: this.state.preview },
      {
        /* Always confirm before a send, a retry, or a resume. */
        onConfirm: () => (
          this.state.interrupted
            ? this.resumeSend()
            : this.send(this.state.preview.totals.willCreate)
        ),
        onCancel: () => {}
      }
    );

    dialog.open(this.element);
  }

  /** Send the shifts, and follow the job.
   *
   * Use a new key for each attempt. Reuse a key only to retry the same
   * request. Use a new key to send the remaining shifts.
   *
   * @param {number} expected What the operator was shown.
   * @returns {Promise<void>} Resolves when the screen is following the
   *     job.
   */
  async send(expected) {
    return this.write(() => sendRun(
      this.state.run.id,
      expected,
      idempotencyKey()
    ));
  }

  /** Resume the interrupted job.
   *
   * The user must confirm this, as for a send. The request does not
   * include a number of shifts.
   *
   * @returns {Promise<void>} Resolves when the screen is following the
   *     job.
   */
  async resumeSend() {
    return this.write(() => resumeJob(this.state.jobId));
  }

  /** Start a write to Amplify, and follow the job that does it.
   *
   * Used to send and to resume.
   *
   * @param {Function} ask Sends the request that returns the job.
   * @returns {Promise<void>} Resolves when the screen is following the
   *     job.
   */
  async write(ask) {
    /* Save the current rows, to restore if the request is refused. */
    const before = this.state.rows;

    this.state.notice = '';
    this.state.rows = this.state.preview.rows.map(
      (row) => waitingRow(row.needId, row.title === null
        ? row.needId
        : row.title)
    );
    this.state.total = this.state.rows.length;
    this.state.running = true;
    this.draw();

    try {
      const job = await ask();

      /* Change this only after the request succeeds. If it is refused,
       * the job is still interrupted. */
      this.state.interrupted = false;
      this.follow(job);
    } catch (error) {
      /* Nothing was sent, so show the preview. The number of shifts may
       * have changed. */
      this.state.running = false;
      this.state.failure = this.asApiError(error);
      this.state.rows = before;
      this.draw();
      this.read();
    }
  }

  /** Show a send that is already active.
   *
   * The stream includes all of the job's events. Do not read from
   * Amplify.
   *
   * @param {Object} job The job, as the service reports it.
   * @returns {void}
   */
  attach(job) {
    this.state.running = true;
    this.follow(job);
    this.draw();
  }

  /** Follow one job until it is over.
   *
   * @param {Object} job The job doing the send.
   * @returns {void}
   */
  follow(job) {
    this.state.jobId = job.id;
    this.state.lost = false;
    this.state.attempts = 0;

    this.source = watchJob(job, this);

    this.draw();
  }

  /** Say that the connection dropped.
   *
   * The send did not fail. The browser reconnects and receives the
   * events it missed.
   *
   * @returns {void}
   */
  lost() {
    this.state.lost = true;
    this.draw();
  }

  /** Return the row for one opportunity, adding it when it is new.
   *
   * Adds a row if there is none, because a page that did not start the
   * send has no preview.
   *
   * @param {string} needId Which opportunity.
   * @param {string} [title] The opportunity's title, if the event has
   *     it.
   * @returns {Object} The row.
   */
  rowFor(needId, title = '') {
    let row = this.state.rows.find((each) => each.needId === needId);

    if (row === undefined) {
      row = waitingRow(
        needId,
        title || this.titles.get(needId) || needId
      );
      this.state.rows.push(row);
    }

    if (title) {
      row.title = title;
    }

    return row;
  }

  /** Handle an event from the job.
   *
   * @param {string} kind What happened.
   * @param {Object} payload The event's data.
   * @returns {void}
   */
  reported(kind, payload) {
    this.state.lost = false;

    if (kind === 'sending_started') {
      /* Use this total, and not the number of rows. */
      this.state.total = payload.opportunities;
      this.startedAnAttempt();
    }

    if (kind === 'step_started' && payload.step === READ_OPPORTUNITY) {
      this.rowFor(payload.subject).state = SENDING;
    }

    if (kind === 'opportunity_sent') {
      const row = this.rowFor(payload.needId, payload.title);

      row.state = DONE;
      row.created = payload.shifts.length;
      row.skipped = payload.skipped;
    }

    this.draw();
  }

  /** Begin an attempt, letting go of what an earlier one reported.
   *
   * **A resumed job's stream includes its earlier attempts.** Show only
   * the latest attempt.
   *
   * Keep the rows, but clear their results.
   *
   * @returns {void}
   */
  startedAnAttempt() {
    if (this.state.attempts > 0) {
      for (const row of this.state.rows) {
        row.state = WAITING;
        row.created = 0;
        row.skipped = 0;
        row.detail = '';
      }
    }

    this.state.attempts += 1;
  }

  /** Handle the last event from the job.
   *
   * A send stops when an opportunity fails, so only the active row
   * failed. Later rows stay waiting.
   *
   * @param {Object} ending The job's identifier, status and detail.
   * @returns {void}
   */
  finished(ending) {
    this.state.running = false;
    this.state.lost = false;
    this.state.interrupted = ending.status === INTERRUPTED;

    if (ending.status !== SUCCEEDED) {
      const reached = this.state.rows.find(
        (row) => row.state === SENDING
      );

      if (reached !== undefined) {
        /* If the send was interrupted, Amplify may have created this
         * opportunity's shifts. If it failed, the service received an
         * error. */
        reached.state = this.state.interrupted ? UNKNOWN : FAILED;
        reached.detail = ending.detail || '';
      }
    }

    this.draw();
  }

  /** Read the preview again, and confirm what is left to send.
   *
   * **Used both to retry and to resume.**
   *
   * **Load a new preview, and confirm again.** Do not send the new
   * number without confirming it, because the user has not reviewed the
   * changes.
   *
   * If there is nothing to send, shows a message and does not send a
   * request.
   *
   * @returns {Promise<void>} Resolves when the dialog opens, or when
   *     there is nothing to send.
   */
  async retry() {
    this.state.notice = '';
    await this.read();

    if (this.state.failure !== null) {
      return;
    }

    if (this.state.preview.totals.willCreate === 0) {
      /* Keep the rows, which show the send's progress. */
      this.state.notice = RETRY_NOTHING;
      this.draw();

      return;
    }

    this.confirm();
  }

  /** Put a reference on the clipboard.
   *
   * @param {string} reference What to copy.
   * @returns {Promise<void>} When it has been copied.
   */
  async copy(reference) {
    try {
      await navigator.clipboard.writeText(reference);
      this.state.copied = reference;
    } catch (error) {
      /* The browser refused, but the reference is still on the screen. */
      console.error(error);
    }

    this.draw();
  }

  /** Return the preview screen.
   *
   * @returns {Array<Node>} The preview's elements.
   */
  previewScreen() {
    const { preview } = this.state;
    const handlers = {
      onConfirm: () => this.confirm(),
      onBack: () => this.handlers.onBack(),
      onReread: () => this.read()
    };

    return [
      el(
        'div',
        { class: 'preview-main' },
        el(
          'div',
          { class: 'preview-head' },
          el('h1', { class: 'screen-title', text: 'Preview' }),
          /* Show the run's status, because it may have already sent
           * some shifts. */
          this.state.run.sentAt === null
            ? el('span', {
              class: 'tag tag-outline',
              text: 'Not sent'
            })
            : el('span', {
              class: 'tag tag-accent',
              text: phrase('runStatus', this.state.run.status)
            })
        ),
        /* Show this message only while the preview loads. */
        preview === null && !this.state.reading
          ? null
          : el('p', {
            class: 'muted meta preview-line',
            text: preview === null ? READING : summaryLine(preview)
          }),
        this.state.notice === ''
          ? null
          : el(
            'p',
            { class: 'preview-notice meta', role: 'status' },
            icon('info'),
            el('span', { text: this.state.notice })
          ),
        preview === null ? null : previewTable(preview),
        previewActions(this.state, handlers)
      ),
      preview === null
        ? null
        : el(
          'div',
          { class: 'preview-side' },
          checksCard(preview, this.state.run)
        )
    ];
  }

  /** Draw whichever of the two screens is the current one.
   *
   * Shows either the preview or the send's progress.
   *
   * @returns {void}
   */
  draw() {
    /* Keep the dialog open during a redraw. */
    const dialog = this.element.querySelector('.scrim');
    const showing = this.state.jobId === null
      ? el('div', { class: 'preview' }, this.previewScreen())
      : sendingScreen(this.state, {
        onBack: () => this.handlers.onBack(),
        onRetry: () => this.retry(),
        onCopy: (reference) => this.copy(reference)
      });

    this.element.replaceChildren(showing);

    if (dialog !== null) {
      this.element.append(dialog);
    }
  }

  /** Stop following the job, without stopping the job.
   *
   * Stops following the job when the user leaves. The send continues.
   *
   * @returns {void}
   */
  release() {
    if (this.source !== undefined) {
      this.source.close();
    }
  }
}
