#!/usr/bin/env python3
""" Progress and result reporting for the core.

    The core calls a 'Reporter' to report its progress.  The command
    line prints the progress, and the API service records it as job
    events.

    Each method reports an event, and not its text.  The reporter
    decides what to show.

    Clients have the text for each step.  Tests check that
    'star_pass_cli._sending' and 'web/phrases.json' include every step.

    'Reporter' does nothing, so it is the default.
"""
# These methods do not use their arguments.  Subclasses do.
# pylint: disable=unused-argument

# Imports - Python Standard Library
from dataclasses import dataclass
from typing import Any, Dict, List


# The IDs of the steps.  Use a separate step for each task that can
# fail, such as reading from the calendar or from Amplify.
STEP_READ_CALENDAR = 'read_calendar'
STEP_FILTER_EVENTS = 'filter_events'
STEP_MATCH_EVENTS = 'match_events'
STEP_READ_OPPORTUNITIES = 'read_opportunities'
STEP_STORE_EVENTS = 'store_events'
STEP_READ_OPPORTUNITY = 'read_opportunity'

# All steps.  Tests check that each client has text for every step.
STEPS = (
    STEP_READ_CALENDAR,
    STEP_FILTER_EVENTS,
    STEP_MATCH_EVENTS,
    STEP_READ_OPPORTUNITIES,
    STEP_STORE_EVENTS,
    STEP_READ_OPPORTUNITY
)


@dataclass(frozen=True)
class ShiftBatch:
    """ One opportunity's shifts, as they were sent.

        Attributes:
            index (int):
                Position of this opportunity in the run, from one.

            need_id (str | int):
                Amplify need ID the shifts were created under.

            title (str):
                Amplify opportunity title.

            url (str):
                Amplify API URL for the opportunity's shifts.

            shifts (List[Dict[str, Any]]):
                The created shifts, each with a start time and a
                duration.  Empty if they were all already in Amplify.

            skipped (int):
                The number of shifts that were already in Amplify.

            payload (Dict[str, Any]):
                The request body.  It has no shifts if no request was
                made.
    """

    index: int
    need_id: str | int
    title: str
    url: str
    shifts: List[Dict[str, Any]]
    skipped: int
    payload: Dict[str, Any]


class Reporter:
    """ Accepts progress events and discards them.

        The default reporter, and the base class for other reporters.
    """

    def step_started(
            self,
            step: str,
            subject: str = ''
    ) -> None:
        """ A named unit of work began.

            Args:
                step (str):
                    The step's ID, from 'STEPS'.  Clients have its text.

                subject (str, optional):
                    The step's subject, such as a need ID.  Defaults to
                    an empty string, for a step with no subject.

            Returns:
                None.
        """

        return None

    def step_finished(self) -> None:
        """ The step most recently started completed successfully.

            Args:
                None.

            Returns:
                None.
        """

        return None

    def step_failed(self) -> None:
        """ The step most recently started did not complete.

            Call this before logging and raising the error.  The
            exception has the reason.

            Args:
                None.

            Returns:
                None.
        """

        return None

    def sending_started(
            self,
            opportunities: int
    ) -> None:
        """ The run began sending shift data to Amplify.

            **Report the total from the send itself**, so that a resumed
            send has the correct total.  Do not read a preview for the
            total, because the send may be writing to Amplify.

            Args:
                opportunities (int):
                    The number of opportunities in the send.

            Returns:
                None.
        """

        return None

    def slack_dry_run(
            self,
            payload: List[Dict[str, Any]]
    ) -> None:
        """ A Slack post was prepared but not sent.

            Includes the message's blocks, and not their text.

            Args:
                payload (List[Dict[str, Any]]):
                    The Block Kit blocks for the message.

            Returns:
                None.
        """

        return None

    def summary_skipped(self) -> None:
        """ There were no shifts in the window, so there was no message.

            This is not an error.

            Args:
                None.

            Returns:
                None.
        """

        return None

    def opportunity_sent(
            self,
            batch: ShiftBatch
    ) -> None:
        """ One opportunity's turn in the send is over.

            Call this for every opportunity, including one with no new
            shifts, so that the count reaches the total.

            Check mode also calls this.

            Args:
                batch (ShiftBatch):
                    The opportunity, its created shifts, and the shifts
                    it already had.

            Returns:
                None.
        """

        return None
