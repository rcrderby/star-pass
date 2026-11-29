/* Matches addresses to screens.
 *
 * Every screen has an address, for reloading and for Back.
 *
 * Uses the History API. The frontend service returns the page **only
 * for the addresses in its list**. `tests/test_web_routes.py` checks
 * that the lists match.
 *
 * A route can have a run ID. It does not include the search, filters,
 * or closed groups.
 */

// Imports - Local
import { remember, restore } from './scroll.js';

/* What each route is called, so that nothing matches on a spelling.
 */
export const HOME = 'home';
export const RUNS = 'runs';
export const RUN = 'run';
export const RUN_UNCOLLECTED = 'runUncollected';
export const RUN_PREVIEW = 'runPreview';
export const RUN_SENT = 'runSent';
export const SETTINGS = 'settings';

/* The screens that have an address.
 *
 * Put more specific routes first.
 *
 * A job does not have its own address. A run with an active job shows
 * the job.
 */
export const ROUTES = [
  { name: HOME, path: '/' },
  { name: RUNS, path: '/runs' },
  { name: RUN_UNCOLLECTED, path: '/runs/{runId}/uncollected' },
  { name: RUN_PREVIEW, path: '/runs/{runId}/preview' },
  { name: RUN_SENT, path: '/runs/{runId}/sent' },
  { name: RUN, path: '/runs/{runId}' },
  { name: SETTINGS, path: '/settings' }
];

/* Matches a run ID, which cannot include a slash. */
const SEGMENT = '([^/]+)';

/* The placeholder in the table above, wherever it appears. */
const PLACEHOLDER = /\{[^}]+\}/gu;

/** Return the pattern a route matches paths with.
 *
 * @param {string} path The route's path, with its placeholder.
 * @returns {RegExp} What it matches.
 */
function pattern(path) {
  return new RegExp(`^${path.replace(PLACEHOLDER, SEGMENT)}$`, 'u');
}

/** Return an address in a standard format.
 *
 * Removes a trailing slash, except from '/'. An empty address becomes
 * '/'.
 *
 * @param {string} path The address.
 * @returns {string} The path to match on.
 */
function tidied(path) {
  if (path === '' || path === '/') {
    return '/';
  }

  return path.endsWith('/') ? path.slice(0, -1) : path;
}

/** Return the screen a path names, and the run it is over.
 *
 * @param {string} path The address.
 * @returns {Object|null} The route and its run ID, or null when there
 *     is no match.
 */
export function match(path) {
  const asked = tidied(path);

  for (const route of ROUTES) {
    const found = pattern(route.path).exec(asked);

    if (found !== null) {
      return { name: route.name, runId: found[1] || '' };
    }
  }

  return null;
}

/** Return the path for a screen.
 *
 * @param {string} name Which screen, from the names above.
 * @param {string} [runId] The run it is over, where it has one.
 * @returns {string} The path.
 */
export function pathFor(name, runId = '') {
  const route = ROUTES.find((each) => each.name === name);

  if (route === undefined) {
    throw new Error(`No route named ${name}`);
  }

  return route.path.replace(PLACEHOLDER, runId);
}

/** Changes the address, and shows its screen.
 *
 * Screens must use this class to change the address.
 */
export class Router {
  /** Start routing.
   *
   * @param {Function} onRoute Shows a route's screen. Called with the
   *     match, or null.
   */
  constructor(onRoute) {
    this.onRoute = onRoute;

    /* The current screen's address. Use this, and not 'location', to
     * save the scroll position, because 'location' may have already
     * changed. */
    this.at = tidied(window.location.pathname);

    /* Back and Forward change the address before this event. */
    window.addEventListener('popstate', () => this.draw());
  }

  /** Draw whatever the address currently names.
   *
   * Saves the previous address's scroll position, and restores the new
   * address's.
   *
   * Keeps the scroll position if the address is the same.
   *
   * @returns {void}
   */
  draw() {
    const entering = tidied(window.location.pathname);
    const moving = entering !== this.at;

    if (moving) {
      remember(this.at);
    }

    this.at = entering;
    this.onRoute(match(window.location.pathname));

    if (moving) {
      restore(entering);
    }
  }

  /** Go to a path, adding it to the history.
   *
   * Adds the address to the history, unless it is the current address.
   *
   * @param {string} path Where to go.
   * @returns {void}
   */
  go(path) {
    if (tidied(path) === tidied(window.location.pathname)) {
      this.draw();

      return;
    }

    window.history.pushState(null, '', path);
    this.draw();
  }

  /** Say where the page is without adding to the history.
   *
   * Use this when the user did not select the address, such as for a
   * new collection's run. Back skips the previous address.
   *
   * @param {string} path Where the page turned out to be.
   * @returns {void}
   */
  say(path) {
    window.history.replaceState(null, '', path);
  }
}
