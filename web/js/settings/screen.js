/* Settings: what this service is running on, and what it will not do.
 *
 * Read-only. **Do not add a way to change a credential.** To change
 * one, change the secret and restart the service.
 *
 * **Do not test credentials when the screen opens**, because tests send
 * requests and have a rate limit. Before a test, show that the
 * credential has not been checked.
 *
 * **This screen has the motion setting**, with three levels. The top
 * bar has the theme setting. The browser stores both.
 *
 * Each credential can have one active request. Show a refused request
 * beside its credential. If the settings cannot be read, show an error
 * for the whole screen.
 */

import {
  ApiError,
  getConfig,
  getVersion,
  testCalendarCredential,
  testCredential
} from '../api.js';
import { el, fill, icon } from '../dom.js';
import { failureState } from '../screens.js';
import { resolvedSettings, stateRows } from './configuration.js';

/* The three levels the page moves at, in the order they escalate. */
const MOTIONS = [
  { key: 'off', word: 'Off' },
  { key: 'subtle', word: 'Subtle' },
  { key: 'smooth', word: 'Smooth' }
];

/* The heading when the settings cannot be read. */
const UNREADABLE = 'These settings could not be read';

/* The heading and the line under it. */
const TITLE = 'Settings';
const LEDE = (
  'Service and state configuration'
);

/* The label for the service's settings. */
const READ_ONLY = 'read only';

/* The label for settings that the browser stores. */
const THIS_BROWSER = 'this browser';

const CREDENTIALS_HEADING = 'Credentials';
const CREDENTIALS_NOTE = (
  'This application loads Amplify and League Calendar credentials from '
  + 'environment variables during startup. Credential changes require '
  + 'an application restart.'
);

const CONFIGURATION_HEADING = 'Configuration';
const CONFIGURATION_NOTE = (
  'This application loads these values from environment variables '
  + 'during startup. Configuration changes require an application '
  + 'restart.'
);

const STATE_HEADING = 'State Configuration';
const STATE_NOTE = 'Retention periods for run data';

const APPEARANCE_HEADING = 'Appearance';
const APPEARANCE_NOTE = (
  'Motion and theme settings for this browser. Operating system '
  + 'settings override browser settings.'
);
const MOTION_LABEL = 'Motion';

/* Each credential's text, and the function that tests it. Use the name
 * of its service, and not of its environment variable. */
const CREDENTIALS = [
  {
    key: 'amplify',
    label: 'Amplify Credential',
    need: 'Click the Test button to make a live call to Amplify.',
    test: testCredential
  },
  {
    key: 'calendar',
    label: 'League Calendar Credential',
    need: (
      'Click the Test button to make a live call to the League '
      + 'Calendar.'
    ),
    test: testCalendarCredential
  }
];

/* How each calendar is named under the League Calendar card. */
const CALENDAR_LABEL = '{calendar} calendar';

/* The text for a credential test's rate limit. */
const TEST_NOTE = 'Allows {attempts} {tests} per {window}.';

/* Hides all but the last four characters of a credential. */
const MASK = '••••••••••••••••••••';

/* The text before a test, during a test, and for each result. */
const UNCHECKED = 'Not checked yet';
const CHECKING = 'Checking now';
const WORKING = 'Working';
const NOT_WORKING = 'Not working';

const TEST = 'Test';
const TESTING = 'Checking';

/* The message when a test is refused. This does not mean that the
 * credential failed. */
const REFUSED = 'The credential could not be tested.';

/* The message for a rate limit with no time to wait. Otherwise, the
 * button shows the time. */
const COME_BACK_SOON = 'Try again shortly.';

/* The button's label during the wait. */
const COME_BACK = 'Try again in {seconds}s';

/* Where the version is shown, and what it is called. */
const VERSION_LABEL = 'Running star-pass';

/** Return the state of a credential that has not been tested.
 *
 * @returns {Object} The state, with no result, request, or error.
 */
function untested() {
  return {
    answer: null,
    testing: false,
    refusal: null,
    /* The time when another test is allowed, or 0. */
    waitUntil: 0
  };
}

/** Return how many whole seconds the caller still has to wait.
 *
 * Uses the end time, because browsers can delay timers in background
 * tabs.
 *
 * @param {Object} test A credential test's state.
 * @returns {number} The number of seconds, which is not below 0.
 */
function secondsLeft(test) {
  if (test.waitUntil === 0) {
    return 0;
  }

  return Math.max(0, Math.ceil((test.waitUntil - Date.now()) / 1000));
}

/** Return one section of the screen.
 *
 * @param {Object} options What it is.
 * @param {string} options.heading What it is called.
 * @param {string} [options.tag] The pill beside the heading.
 * @param {string} options.note The line under the heading.
 * @param {...(Node|Array|null)} contents The section's contents.
 * @returns {HTMLElement} The section.
 */
function section({ heading, tag = '', note }, ...contents) {
  return el(
    'section',
    { class: 'settings-section' },
    el(
      'div',
      { class: 'settings-head' },
      el('h2', { text: heading }),
      tag ? el('span', { class: 'tag tag-neutral', text: tag }) : null
    ),
    el('p', { class: 'settings-note muted meta', text: note }),
    contents
  );
}

/** Return the text and icon for a test's result.
 *
 * @param {boolean} working Whether it worked.
 * @returns {Object} The words and the icon beside them.
 */
function answeredStatus(working) {
  return working
    ? { words: WORKING, glyph: 'check-circle', alert: false }
    : { words: NOT_WORKING, glyph: 'warning-circle', alert: true };
}

/** Return the credential's status.
 *
 * @param {Object} test A credential test's state.
 * @returns {Object} The words and the icon beside them.
 */
function credentialStatus(test) {
  if (test.testing) {
    return { words: CHECKING, glyph: 'circle-notch', alert: false };
  }

  if (test.answer === null) {
    return { words: UNCHECKED, glyph: 'circle-dashed', alert: false };
  }

  return answeredStatus(test.answer.working);
}

/** Return the CSS class for a status.
 *
 * @param {Object} status The status.
 * @param {boolean} [checking] Whether a test is in the air.
 * @returns {string} Its classes.
 */
function statusClass(status, checking = false) {
  const classes = ['settings-status', 'note'];

  if (status.alert) {
    classes.push('settings-status-alert');
  }

  if (checking) {
    classes.push('settings-checking');
  }

  return classes.join(' ');
}

/** Return a status line: an icon and the words beside it.
 *
 * @param {Object} status The status.
 * @param {boolean} [checking] Whether a test is in the air.
 * @returns {HTMLElement} The line.
 */
function statusLine(status, checking = false) {
  return el(
    'span',
    { class: statusClass(status, checking), role: 'status' },
    icon(status.glyph),
    el('span', { text: status.words })
  );
}

/** Return the text for a credential's last four characters.
 *
 * Only a test returns these characters.
 *
 * @param {Object} test A credential test's state.
 * @returns {HTMLElement|null} The text, or null before a test.
 */
function maskedValue(test) {
  if (test.answer === null || !test.answer.lastFour) {
    return null;
  }

  return el('span', {
    class: 'mono muted meta settings-masked',
    text: `${MASK} ends ${test.answer.lastFour}`
  });
}

/** Return the reason a test was refused.
 *
 * For a rate limit, shows only the service's message. Otherwise, also
 * says that the credential could not be tested.
 *
 * @param {ApiError} refusal The error from the request.
 * @param {boolean} waiting Whether the button is counting down.
 * @returns {HTMLElement} The line.
 */
function refusalLine(refusal, waiting) {
  /* The button shows the time to wait. If there is no time, say to
   * wait. */
  const said = refusal.isTooOften
    ? `${refusal.detail}${waiting ? '' : ` ${COME_BACK_SOON}`}`
    : `${REFUSED} ${refusal.detail}`;

  return el(
    'p',
    { class: 'settings-reason note', role: 'alert' },
    el('span', { text: said }),
    refusal.reference
      ? el(
        'span',
        { class: 'muted micro failure-reference' },
        'Reference ID ',
        el('span', { class: 'mono', text: refusal.reference })
      )
      : null
  );
}

/** Return the test button.
 *
 * Disable the button during a test and during the wait for the rate
 * limit.
 *
 * @param {Object} test A credential test's state.
 * @param {Function} onTest What pressing it does.
 * @returns {HTMLElement} The button.
 */
function testButton(test, onTest) {
  const waiting = secondsLeft(test);
  const classes = ['btn', 'btn-secondary', 'settings-test'];

  if (test.testing) {
    classes.push('settings-checking');
  }

  if (test.testing) {
    return el(
      'button',
      {
        type: 'button',
        class: classes.join(' '),
        disabled: true,
        onclick: onTest
      },
      icon('circle-notch'),
      TESTING
    );
  }

  if (waiting > 0) {
    return el(
      'button',
      {
        type: 'button',
        class: classes.join(' '),
        disabled: true,
        onclick: onTest
      },
      icon('clock'),
      COME_BACK.replace('{seconds}', String(waiting))
    );
  }

  return el(
    'button',
    {
      type: 'button',
      class: classes.join(' '),
      disabled: false,
      onclick: onTest
    },
    icon('plugs-connected'),
    TEST
  );
}

/** Return each calendar's result.
 *
 * Only a League Calendar test returns these results.
 *
 * @param {Object} test A credential test's state.
 * @returns {HTMLElement|null} The list, or null.
 */
function calendarList(test) {
  if (test.answer === null || !test.answer.calendars?.length) {
    return null;
  }

  return el(
    'ul',
    { class: 'settings-calendars' },
    test.answer.calendars.map((access) => el(
      'li',
      { class: 'settings-calendar' },
      el(
        'div',
        { class: 'settings-credential-line' },
        el('span', {
          class: 'settings-credential-label',
          text: CALENDAR_LABEL.replace('{calendar}', access.calendar)
        }),
        statusLine(answeredStatus(access.working))
      ),
      access.reason === null
        ? null
        : el('p', {
          class: 'settings-reason note',
          role: 'alert',
          text: access.reason
        })
    ))
  );
}

/** Return a rate limit's window, worded to follow "per".
 *
 * @param {number} seconds The window's length.
 * @returns {string} Such as 'minute' or '30 seconds'.
 */
function perWindow(seconds) {
  if (seconds === 60) {
    return 'minute';
  }

  if (seconds % 60 === 0) {
    return `${seconds / 60} minutes`;
  }

  return `${seconds} seconds`;
}

/** Return how often each credential may be tested.
 *
 * @param {Object|null} limit The service's 'credentialTestLimit'.
 * @returns {string|null} The text, or null when there is no limit.
 */
function testNote(limit) {
  if (!limit) {
    return null;
  }

  return TEST_NOTE
    .replace('{attempts}', String(limit.attempts))
    .replace('{tests}', limit.attempts === 1 ? 'test' : 'tests')
    .replace('{window}', perWindow(limit.windowSeconds));
}

/** Return one credential's card.
 *
 * @param {Object} credential Which credential, from 'CREDENTIALS'.
 * @param {Object} test Its test, as the card shows it.
 * @param {string|null} note How often it may be tested.
 * @param {Function} onTest What the button does.
 * @returns {HTMLElement} The card.
 */
function credentialCard(credential, test, note, onTest) {
  return el(
    'div',
    { class: 'card elev-sm settings-credential' },
    el(
      'div',
      { class: 'settings-credential-line' },
      el('span', {
        class: 'settings-credential-label',
        text: credential.label
      }),
      maskedValue(test),
      statusLine(credentialStatus(test), test.testing),
      testButton(test, onTest)
    ),
    el('span', { class: 'muted note', text: credential.need }),
    note === null ? null : el('span', { class: 'muted micro', text: note }),
    /* The reason the credential was refused. */
    test.answer === null || test.answer.reason === null
      ? null
      : el('p', {
        class: 'settings-reason note',
        role: 'alert',
        text: test.answer.reason
      }),
    calendarList(test),
    /* The test was refused. An error with a status of 500 or above has
     * a reference and no reason. */
    test.refusal === null
      ? null
      : refusalLine(test.refusal, secondsLeft(test) > 0)
  );
}

/** Return the control that sets how much the page moves.
 *
 * @param {Appearance} appearance The page's settings.
 * @param {Function} onChoose What choosing one does.
 * @returns {HTMLElement} The row.
 */
function motionControl(appearance, onChoose) {
  return el(
    'div',
    { class: 'settings-motion' },
    el('span', { class: 'settings-motion-label', text: MOTION_LABEL }),
    el(
      'div',
      { class: 'seg', role: 'group', 'aria-label': MOTION_LABEL },
      MOTIONS.map((motion) => el(
        'button',
        {
          type: 'button',
          class: 'seg-opt',
          'aria-pressed': String(appearance.motion === motion.key),
          onclick: () => onChoose(motion.key)
        },
        motion.word
      ))
    )
  );
}

/**
 * The settings screen and its state.
 */
export class SettingsScreen {
  /** Set up the screen, and load the settings.
   *
   * @param {Object} what The screen's data.
   * @param {Appearance} what.appearance The page's theme and motion.
   * @param {Object} handlers The screen's navigation handlers.
   * @param {Function} handlers.onBack Returns to the previous screen.
   */
  constructor({ appearance }, handlers) {
    this.appearance = appearance;
    this.handlers = handlers;

    this.state = {
      config: null,
      version: '',
      failure: null,
      /* Each credential's test, by its key in 'CREDENTIALS'. */
      tests: Object.fromEntries(
        CREDENTIALS.map((credential) => [credential.key, untested()])
      )
    };

    /* The timer that updates the time to wait, or null. */
    this.ticking = null;

    this.element = el('div', { class: 'screen settings' });
    this.draw();
    this.read();
  }

  /** Read the settings and the version, and draw them.
   *
   * Sends both requests at the same time, so that their results are
   * consistent.
   *
   * @returns {Promise<void>} Resolves after the screen displays.
   */
  async read() {
    try {
      const [config, version] = await Promise.all([
        getConfig(),
        getVersion()
      ]);

      this.state.config = config;
      this.state.version = version.version;
    } catch (error) {
      this.state.failure = this.asApiError(error);
    }

    this.draw();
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

  /** Test a credential.
   *
   * Replaces the previous result and any error.
   *
   * @param {Object} credential Which credential, from 'CREDENTIALS'.
   * @returns {Promise<void>} Resolves when the result is shown.
   */
  async test(credential) {
    const test = this.state.tests[credential.key];

    test.testing = true;
    test.refusal = null;
    test.waitUntil = 0;
    this.draw();

    try {
      test.answer = await credential.test();
    } catch (error) {
      const refusal = this.asApiError(error);

      test.refusal = refusal;
      test.answer = null;

      if (refusal.isTooOften && refusal.retryAfter > 0) {
        test.waitUntil = Date.now() + (refusal.retryAfter * 1000);
        this.startTicking();
      }
    } finally {
      test.testing = false;
      this.draw();
    }
  }

  /** Redraw the screen every second until no credential has a time to
   * wait.
   *
   * @returns {void}
   */
  startTicking() {
    if (this.ticking !== null) {
      return;
    }

    this.ticking = setInterval(
      () => {
        const tests = Object.values(this.state.tests);

        /* Clear the rate limit message at the end of the wait. The
         * status is then unchecked.
         *
         * Only a rate limit sets a time to wait, and the button is
         * disabled until then. */
        tests
          .filter((test) => test.waitUntil !== 0 && secondsLeft(test) === 0)
          .forEach((test) => {
            test.refusal = null;
            test.waitUntil = 0;
          });

        /* Stop the timer before the redraw, so that an error does not
         * leave it running. */
        if (tests.every((test) => test.waitUntil === 0)) {
          this.stopTicking();
        }

        this.draw();
      },
      1000
    );
  }

  /** Let go of the tick.
   *
   * @returns {void}
   */
  stopTicking() {
    if (this.ticking !== null) {
      clearInterval(this.ticking);
      this.ticking = null;
    }
  }

  /** Stop the timer when the user leaves the screen.
   *
   * Otherwise, it would keep redrawing a screen that is not on the
   * page.
   *
   * @returns {void}
   */
  release() {
    this.stopTicking();
  }

  /** Set how much the page moves, and show which is chosen.
   *
   * @param {string} motion One of the three levels.
   * @returns {void}
   */
  moveBy(motion) {
    this.appearance.moveBy(motion);
    this.draw();
  }

  /** Return the top of the screen, which is shown before the settings
   * load.
   *
   * @returns {HTMLElement} The heading, its line, and the way back.
   */
  head() {
    return el(
      'div',
      { class: 'settings-top' },
      el(
        'button',
        {
          type: 'button',
          class: 'btn btn-secondary btn-icon',
          'aria-label': 'Back',
          title: 'Back',
          onclick: () => this.handlers.onBack()
        },
        icon('arrow-left')
      ),
      el(
        'div',
        {},
        el('h1', { class: 'screen-title', text: TITLE }),
        el('span', { class: 'muted meta', text: LEDE }),

        /* Show the version at the top of the screen, so that it is easy
         * to find.
         *
         * Show it only after it loads, so that there is no empty line. */
        this.state.version === ''
          ? null
          : el(
            'span',
            { class: 'settings-version muted micro' },
            `${VERSION_LABEL} `,
            el('span', { class: 'mono', text: this.state.version })
          )
      )
    );
  }

  /** Return the sections, after the settings load.
   *
   * @returns {Array<Node>} The sections.
   */
  sections() {
    const { config } = this.state;

    return [
      section(
        {
          heading: CREDENTIALS_HEADING,
          tag: READ_ONLY,
          note: CREDENTIALS_NOTE
        },
        CREDENTIALS.map((credential) => credentialCard(
          credential,
          this.state.tests[credential.key],
          testNote(config.credentialTestLimit),
          () => this.test(credential)
        ))
      ),
      section(
        {
          heading: CONFIGURATION_HEADING,
          tag: READ_ONLY,
          note: CONFIGURATION_NOTE
        },
        resolvedSettings(config)
      ),
      section(
        { heading: STATE_HEADING, tag: READ_ONLY, note: STATE_NOTE },
        stateRows(config.retention)
      ),
      section(
        {
          heading: APPEARANCE_HEADING,
          tag: THIS_BROWSER,
          note: APPEARANCE_NOTE
        },
        motionControl(this.appearance, (motion) => this.moveBy(motion))
      ),
    ];
  }

  /** Return the sections, an error, or nothing while the settings load.
   *
   * @returns {Array<Node>|Node|null} The body.
   */
  body() {
    if (this.state.failure !== null) {
      return failureState(this.state.failure, UNREADABLE);
    }

    if (this.state.config === null) {
      return null;
    }

    return this.sections();
  }

  /** Draw the screen.
   *
   * @returns {void}
   */
  draw() {
    fill(this.element, this.head(), this.body());
  }
}
