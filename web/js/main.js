/* Starting the page, and which screen it is on.
 *
 * Loads the theme and the text, and then shows the screen for the
 * address.
 *
 * **The address selects the screen.** Buttons, Back, and reloading all
 * use the address.
 *
 * Changing screens reads the run again. Changing **tabs** does not,
 * because that would clear the search, filters, and selection.
 *
 * **A run with an active job opens the job's screen.** A job does not
 * have its own address.
 */

import {
  ApiError,
  collectRun,
  getConfig,
  getJob,
  getRun,
  listRevisions,
  listRuns,
  recollectRun
} from './api.js';
import { CollectDrawer } from './collect/drawer.js';
import { COLLECT_JOBS, CollectingScreen } from './collect/screen.js';
import { fill } from './dom.js';
import { loadPhrases } from './phrases.js';
import {
  HOME,
  RUN,
  RUN_PREVIEW,
  RUN_SENT,
  RUN_UNCOLLECTED,
  RUNS,
  Router,
  SETTINGS,
  pathFor
} from './router.js';
import { RunsScreen } from './runs/screen.js';
import { failureState } from './screens.js';
import {
  ReviewScreen,
  SENT_VIEW,
  SHIFTS_VIEW,
  UNCOLLECTED_VIEW
} from './review/screen.js';
import { SEND_JOB, SendingScreen } from './sending/screen.js';
import { SettingsScreen } from './settings/screen.js';
import { shell } from './shell.js';
import { Appearance } from './theme.js';

/* The tab for each of a run's addresses, and the address for each
 * tab. */
const VIEW_OF = {
  [RUN]: SHIFTS_VIEW,
  [RUN_UNCOLLECTED]: UNCOLLECTED_VIEW,
  [RUN_SENT]: SENT_VIEW
};
const ROUTE_OF = {
  [SHIFTS_VIEW]: RUN,
  [UNCOLLECTED_VIEW]: RUN_UNCOLLECTED,
  [SENT_VIEW]: RUN_SENT
};

/** Draw the page.
 *
 * @returns {Promise<void>} Resolves after the screen displays.
 */
async function start() {
  const appearance = new Appearance();
  const root = document.getElementById('app');
  const main = document.createElement('main');

  main.className = 'main';
  fill(root, shell(appearance, {
    onSettings: () => router.go(pathFor(SETTINGS)),
    homePath: pathFor(RUNS),
    onHome: () => router.go(pathFor(RUNS))
  }), main);

  /* The current screen. A sending screen must close its event stream
   * when the user leaves. */
  let showing = null;

  /* The current screen's run ID, or an empty string. Used to change
   * tabs without reading the run again. */
  let opened = '';

  /* The address to return to from Settings. Defaults to the runs list. */
  let cameFrom = pathFor(RUNS);

  /** Put a screen on, letting go of the one before it.
   *
   * @param {Object} screen The screen to show.
   * @param {string} [runId] The run it is over, where it is over one.
   * @returns {void}
   */
  function show(screen, runId = '') {
    if (showing !== null && showing.release !== undefined) {
      showing.release();
    }

    showing = screen;
    opened = runId;
    fill(main, screen.element);
  }

  /** Show an error in place of the current screen.
   *
   * @param {Error} error What went wrong.
   * @returns {void}
   */
  function failed(error) {
    if (!(error instanceof ApiError)) {
      console.error(error);
    }

    showing = null;

    fill(main, failureState(
      error instanceof ApiError
        ? error
        : new ApiError({ status: 0, detail: String(error.message || error) }),
      undefined,

      /* Try the same address again. If this fails, it shows the error
       * again. */
      () => router.draw()
    ));
  }

  /** Return the job working on a run, when one is.
   *
   * **Returns only an active job.** Do not return an interrupted job,
   * because the user could not go back to the run. The review screen
   * shows a banner for it.
   *
   * @param {Object} run The run, which names its active job.
   * @returns {Promise<Object|null>} The job, or null.
   */
  async function activeJob(run) {
    if (run.activeJobId === null) {
      return null;
    }

    return getJob(run.activeJobId);
  }

  /** Show the job the service stopped in the middle of.
   *
   * Opens the same screen as an active job of that kind, where the user
   * can resume the job.
   *
   * Does not change the address. The run has the interrupted job's ID.
   *
   * @param {Object} run The run, which names the job.
   * @returns {Promise<void>} Resolves after the screen displays.
   */
  async function seeInterrupted(run) {
    try {
      const job = await getJob(run.interruptedJobId);

      if (job.kind === SEND_JOB) {
        show(
          new SendingScreen(
            { run, job },
            { onBack: () => router.go(pathFor(RUN, run.id)) }
          ),
          run.id
        );

        return;
      }

      watchCollection(job, run.calendar);
    } catch (error) {
      failed(error);
    }
  }

  /** Show a collection, and open the run when it finishes.
   *
   * Changes to the run's address when the job has a run, so that
   * reloading shows this screen again. Replaces the address in the
   * history, because the user did not select it.
   *
   * @param {Object} job The job doing it.
   * @param {string} [calendar] Which calendar it reads, when known.
   * @returns {void}
   */
  function watchCollection(job, calendar = '') {
    router.say(pathFor(RUN, job.runId));

    show(
      new CollectingScreen(
        { job, calendar },
        {
          onOpenRun: (runId) => router.go(pathFor(RUN, runId)),
          onLeave: () => router.go(pathFor(RUNS))
        }
      ),
      job.runId
    );
  }

  /** Open the drawer over whatever is on screen.
   *
   * **Read the run before collecting it again**, because edits can
   * change the number of changes to discard.
   *
   * Read it when the drawer opens, and not when the request is sent.
   * Otherwise, the count would always match.
   *
   * @param {Object} config What the deployment was configured with.
   * @param {string} [runId] The run to collect again.
   * @returns {Promise<void>} When the drawer is on screen.
   */
  async function collect(config, runId = '') {
    let run = null;

    if (runId !== '') {
      try {
        run = await getRun(runId);
      } catch (error) {
        failed(error);

        return;
      }
    }

    const drawer = new CollectDrawer(
      { config, run },
      {
        onCollect: (asked) => (
          run === null
            ? collectRun(asked.calendar, asked.window)
            : recollectRun(run.id, asked.expectedChangeCount)
        ),
        onReread: () => getRun(runId),
        onStarted: (job, calendar) => watchCollection(job, calendar)
      }
    );

    drawer.open(root);
  }

  /** Read and show a run.
   *
   * @param {Array<Object>} runs All runs.
   * @param {string} runId Which one to open.
   * @param {string} name The name of the run's route.
   * @returns {Promise<void>} Resolves after the screen displays.
   */
  async function openRun(runs, runId, name) {
    /* Send these requests at the same time, so that their results are
     * consistent. */
    const [run, revisions, config] = await Promise.all([
      getRun(runId),
      listRevisions(runId),
      getConfig()
    ]);

    const job = await activeJob(run);

    /* Open the screen for the active job's kind. */
    if (job !== null && job.kind === SEND_JOB) {
      show(
        new SendingScreen(
          { run, job },
          { onBack: () => router.go(pathFor(RUN, runId)) }
        ),
        runId
      );

      return;
    }

    if (job !== null && COLLECT_JOBS.includes(job.kind)) {
      watchCollection(job, run.calendar);

      return;
    }

    /* A run that may not be sent has no preview. Show the Sent tab if
     * the run has sent shifts, or the run if it has not. */
    if (name === RUN_PREVIEW && run.maySend === false) {
      /* Replaces the preview address in the history, so that Back
       * skips it. */
      router.say(pathFor(run.sentAt ? RUN_SENT : RUN, runId));
      router.draw();

      return;
    }

    if (name === RUN_PREVIEW) {
      show(
        new SendingScreen(
          { run },
          { onBack: () => router.go(pathFor(RUN, runId)) }
        ),
        runId
      );

      return;
    }

    show(
      new ReviewScreen(
        { runs, run, revisions, config, view: VIEW_OF[name] },
        {
          onOpenRun: (chosen) => router.go(pathFor(RUN, chosen)),
          onView: (view) => router.go(pathFor(ROUTE_OF[view], runId)),
          onSeeInterrupted: () => seeInterrupted(run),
          onCollectNew: () => collect(config),
          onCollectAgain: () => collect(config, run.id),
          onPreview: () => router.go(pathFor(RUN_PREVIEW, runId))
        }
      ),
      runId
    );
  }

  /** Draw the runs list.
   *
   * Also shows the message for when there are no runs.
   *
   * @param {Array<Object>} runs All runs.
   * @param {boolean} [missing] Whether the address has a run that does
   *     not exist.
   * @returns {Promise<void>} Resolves after the screen displays.
   */
  async function showList(runs, missing = false) {
    /* Read this before opening the drawer, so that the drawer is not
     * empty. */
    const config = await getConfig();

    show(new RunsScreen(
      { runs, missing },
      {
        onOpenRun: (runId) => router.go(pathFor(RUN, runId)),
        onCollectNew: () => collect(config),
        onChanged: () => router.go(pathFor(RUNS)),
        pathForRun: (runId) => pathFor(RUN, runId)
      }
    ));
  }

  /** Draw the run a path named, or the list when it named none.
   *
   * Read the list each time, because a send changes a run's status.
   *
   * If there is no such run, show a message on the runs list. Do not
   * open a different run.
   *
   * @param {string} name The name of the route.
   * @param {string} [runId] The run it named, where it named one.
   * @returns {Promise<void>} Resolves after the screen displays.
   */
  async function showRuns(name, runId = '') {
    const runs = await listRuns();

    if (name === HOME) {
      await openHome(runs);

      return;
    }

    /* There are no runs, so show the runs list at its own address. If
     * the address has a run, show the message for a missing run. */
    if (name === RUNS || runs.length === 0) {
      if (name !== RUNS) {
        router.say(pathFor(RUNS));
      }

      await showList(runs, name !== RUNS);

      return;
    }

    if (runs.some((run) => run.id === runId)) {
      await openRun(runs, runId, name);

      return;
    }

    router.say(pathFor(RUNS));
    await showList(runs, true);
  }

  /** Draw what the root resolves to.
   *
   * Shows the newest run with an active job. If there is none, shows
   * the runs list.
   *
   * @param {Array<Object>} runs All runs.
   * @returns {Promise<void>} Resolves after the screen displays.
   */
  async function openHome(runs) {
    const working = runs.find((run) => run.activeJobId !== null);

    if (working === undefined) {
      router.say(pathFor(RUNS));
      await showList(runs);

      return;
    }

    router.say(pathFor(RUN, working.id));
    await openRun(runs, working.id, RUN);
  }

  /** Show the settings, over whatever was being looked at.
   *
   * Leaving Settings returns to the previous address, and reads the run
   * again.
   *
   * @returns {void}
   */
  function showSettings() {
    show(new SettingsScreen(
      { appearance },
      { onBack: () => router.go(cameFrom) }
    ));
  }

  /** Draw what an address names.
   *
   * @param {Object|null} route The screen and the run it is over.
   * @returns {Promise<void>} Resolves after the screen displays.
   */
  async function draw(route) {
    if (route === null) {
      /* The service does not return the page for an unknown address, so
       * this can happen only if the page changed it. Show the runs
       * list. */
      router.say(pathFor(RUNS));
      await showRuns(RUNS);

      return;
    }

    if (route.name === SETTINGS) {
      showSettings();

      return;
    }

    /* Save this address, so that Settings can return to it. */
    cameFrom = window.location.pathname;

    /* Change tabs on the current screen, to keep the search, filters,
     * and selection. */
    if (
      showing instanceof ReviewScreen
      && route.runId === opened
      && route.name in VIEW_OF
    ) {
      showing.setView(VIEW_OF[route.name]);

      return;
    }

    await showRuns(route.name, route.runId);
  }

  const router = new Router((route) => draw(route).catch(failed));

  try {
    await loadPhrases();
    router.draw();
  } catch (error) {
    failed(error);
  }
}

start();
