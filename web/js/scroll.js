/** Save the scroll position for each path.
 *
 * Uses the address, which includes the run and the tab.
 *
 * **Waits for the content to load.** Checks whether the page is tall
 * enough until it is, or until a time limit.
 *
 * **Positions are in memory only**, because a run's rows can change
 * before the page is loaded again.
 */

/* The scroll position for each address. */
const places = new Map();

/* How long to wait for the page, and how often to check, in
 * milliseconds. A late change would move the page while the user is
 * reading.
 *
 * Uses a timer, and not a 'ResizeObserver'. */
const GIVE_UP = 2000;
const LOOK_EVERY = 50;

/* The current wait. A new address cancels it. */
let waiting = null;

/** Stop waiting for the page's content.
 *
 * @returns {void}
 */
function stop() {
  if (waiting === null) {
    return;
  }

  window.clearInterval(waiting.looking);
  window.clearTimeout(waiting.timer);
  window.removeEventListener('wheel', waiting.give);
  window.removeEventListener('touchmove', waiting.give);
  window.removeEventListener('keydown', waiting.give);
  waiting = null;
}

/** Return whether the page is tall enough for a scroll position.
 *
 * @param {number} wanted The scroll position.
 * @returns {boolean} Whether the page can scroll to it.
 */
function reaches(wanted) {
  return (
    document.documentElement.scrollHeight - window.innerHeight >= wanted
  );
}

/** Save the scroll position for a path.
 *
 * @param {string} path The path that the user is leaving.
 * @returns {void}
 */
export function remember(path) {
  places.set(path, window.scrollY);
}

/** Restore the scroll position for a path.
 *
 * Go to the top for a new address. Otherwise, the browser keeps the
 * previous scroll position.
 *
 * @param {string} path The path that the user is opening.
 * @returns {void}
 */
export function restore(path) {
  stop();

  const wanted = places.get(path) ?? 0;

  if (wanted === 0 || reaches(wanted)) {
    window.scrollTo(0, wanted);

    return;
  }

  /* Stop waiting if the user scrolls. */
  const give = () => stop();

  waiting = {
    give,
    timer: window.setTimeout(stop, GIVE_UP),
    looking: window.setInterval(
      () => {
        if (reaches(wanted)) {
          window.scrollTo(0, wanted);
          stop();
        }
      },
      LOOK_EVERY
    )
  };

  window.addEventListener('wheel', give, { passive: true });
  window.addEventListener('touchmove', give, { passive: true });
  window.addEventListener('keydown', give);
}

/** Delete every saved scroll position.
 *
 * @returns {void}
 */
export function forget() {
  stop();
  places.clear();
}
