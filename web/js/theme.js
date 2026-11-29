/* Which theme the page is in, and how much it moves.
 *
 * The themes are Day, Night, and Auto, which follows the operating
 * system. Auto is the default, and updates when the system changes.
 *
 * `localStorage` has the settings. If it is not available, use the
 * defaults and do not show an error.
 */

const THEME_KEY = 'star-pass:theme';
const MOTION_KEY = 'star-pass:motion';

export const AUTO = 'auto';
export const DAY = 'day';
export const NIGHT = 'night';

/* The root element's value for each theme. Night is the default in the
 * stylesheet. */
const RESOLVED = { [DAY]: 'day', [NIGHT]: 'night' };

const CHOICES = [AUTO, DAY, NIGHT];
const MOTIONS = ['off', 'subtle', 'smooth'];

const DEFAULT_MOTION = 'subtle';

/* The length of the theme's transition, in milliseconds. This must
 * match the stylesheet. */
const CROSSFADE_MS = 300;

const DARK_QUERY = '(prefers-color-scheme: dark)';

/** Return what was remembered, or a fallback.
 *
 * @param {string} key The setting's key.
 * @param {Array<string>} allowed The valid values.
 * @param {string} fallback The value to use if the saved one is missing
 *     or invalid.
 * @returns {string} The remembered value, or the fallback.
 */
function remembered(key, allowed, fallback) {
  try {
    const kept = localStorage.getItem(key);

    return allowed.includes(kept) ? kept : fallback;
  } catch {
    return fallback;
  }
}

/** Save a setting, if the browser allows it.
 *
 * @param {string} key The setting's key.
 * @param {string} value The setting's value.
 * @returns {void}
 */
function remember(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* The browser does not allow storage. The page still works. */
  }
}

/**
 * The page's theme and how much it moves.
 *
 * One object because the two settings are set the same way, are kept
 * the same way, and are both written onto the same root element.
 */
export class Appearance {
  /** Read what was remembered and put it on the page.
   *
   * @param {HTMLElement} [root] The element to set the attributes on.
   *     Defaults to the root element, which includes the page's
   *     background.
   */
  constructor(root = document.documentElement) {
    this.root = root;
    this.choice = remembered(THEME_KEY, CHOICES, AUTO);
    this.motion = remembered(MOTION_KEY, MOTIONS, DEFAULT_MOTION);
    this.dark = matchMedia(DARK_QUERY);
    this.listeners = new Set();

    /* Auto changes when the operating system's theme changes. */
    this.dark.addEventListener('change', () => {
      if (this.choice === AUTO) {
        this.apply();
      }
    });

    this.apply();
  }

  /** Return which theme is actually showing.
   *
   * @returns {string} `day` or `night`, and never `auto`.
   */
  get resolved() {
    if (this.choice === AUTO) {
      return this.dark.matches ? NIGHT : DAY;
    }

    return this.choice;
  }

  /** Write the current settings onto the root element.
   *
   * @returns {void}
   */
  apply() {
    this.root.dataset.theme = RESOLVED[this.resolved];
    this.root.dataset.motion = this.motion;

    for (const listener of this.listeners) {
      listener(this);
    }
  }

  /** Choose a theme, crossfading to it.
   *
   * @param {string} choice One of `auto`, `day` or `night`.
   * @returns {void}
   */
  choose(choice) {
    if (!CHOICES.includes(choice) || choice === this.choice) {
      return;
    }

    this.choice = choice;
    remember(THEME_KEY, choice);

    /* Set this only while the theme changes, so that the transition
     * does not apply to other changes. The stylesheet turns it off for
     * users who prefer reduced motion. */
    this.root.dataset.theming = '1';
    this.apply();

    clearTimeout(this.crossfade);
    this.crossfade = setTimeout(() => {
      delete this.root.dataset.theming;
    }, CROSSFADE_MS);
  }

  /** Set how much the page moves.
   *
   * @param {string} motion One of `off`, `subtle` or `smooth`.
   * @returns {void}
   */
  moveBy(motion) {
    if (!MOTIONS.includes(motion)) {
      return;
    }

    this.motion = motion;
    remember(MOTION_KEY, motion);
    this.apply();
  }

  /** Add a function to call when a setting changes.
   *
   * @param {Function} listener Called with this object.
   * @returns {void}
   */
  onChange(listener) {
    this.listeners.add(listener);
  }
}
