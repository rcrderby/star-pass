#!/usr/bin/env python3
""" The shapes the contract publishes, and how records become them.

    A package of its own, between the core and the two things that
    speak the contract.  The service answers over HTTP and the command
    line client answers from the same database in the same process,
    and both have to produce the same answer, so the shapes and the
    conversion belong to neither of them.

    Its own package rather than a module inside 'star_pass_api',
    because importing anything from that package runs its '__init__'
    and pulls in the web framework.  A command line client reading a
    run locally would then have acquired a server as a dependency.
    Nothing here imports FastAPI, and a test holds that true.

    Not inside 'star_pass' either: the core knows what is stored, and
    these are the shapes a caller is shown, which are allowed to
    differ and are versioned with the API rather than with the domain.
"""

# Imports - Local
from ._deciding import (
    edited,
    KeyedWrite,
    keyed_write,
    replayed,
    resumable,
    reverted,
    sealed,
    sendable,
    WriteRefusals
)
from ._messages import (
    already_sent,
    already_working,
    blocked_message,
    has_moved,
    key_used_differently,
    no_such_job,
    no_such_run,
    not_interrupted,
    replay,
    REPLAY_ANSWERED,
    REPLAY_DIFFERENT,
    REPLAY_KINDS,
    REPLAY_RUNNING,
    send_in_flight,
    shift_count_moved,
    run_is_sent,
    run_was_sent,
    still_collecting,
    sent_and_kept,
    why_not_change,
    why_not_delete,
    why_not_recollect,
    why_not_resume,
    why_not_send,
    why_not_send_run
)
from ._requests import (
    AddEventRequest,
    CollectRequest,
    EditRequest,
    EventOperationRequest,
    RecollectRequest,
    SendRequest,
    UnmatchedTitleRequest,
    WindowRequest
)
from ._preview_schemas import (
    BlockerView,
    PreviewRowView,
    PreviewTotalsView,
    PreviewView,
    SkippedShiftView
)
from ._credential_schemas import (
    CalendarAccessView,
    CalendarCredentialView,
    CredentialView
)
from ._schemas import (
    ApiModel,
    IDEMPOTENCY_KEY_HEADER,
    CalendarView,
    ConfigView,
    CredentialTestLimitView,
    RetentionView,
    EventRoleView,
    EventView,
    JobView,
    LogEntryView,
    MatchView,
    OpportunityView,
    RevisionView,
    RunCountsView,
    RunDetailView,
    RunView,
    EditView,
    SentOpportunityView,
    SentShiftView,
    UncollectedEventView,
    UncollectedGroupView,
    UnmatchedTitleView,
    WindowView
)
from ._views import (
    previewed,
    to_calendar_credential_view,
    to_config_view,
    to_credential_view,
    to_detail_view,
    to_edit_view,
    to_job_view,
    to_operations,
    to_preview_view,
    to_revision_views,
    to_run_view,
    to_sent_views,
    to_uncollected_views,
    to_unmatched_title_views,
    to_unmatched_view
)

__all__ = [
    'AddEventRequest',
    'ApiModel',
    'IDEMPOTENCY_KEY_HEADER',
    'REPLAY_ANSWERED',
    'REPLAY_DIFFERENT',
    'REPLAY_KINDS',
    'REPLAY_RUNNING',
    'BlockerView',
    'CalendarAccessView',
    'CalendarCredentialView',
    'CalendarView',
    'CollectRequest',
    'ConfigView',
    'CredentialTestLimitView',
    'RetentionView',
    'CredentialView',
    'EventRoleView',
    'EventView',
    'JobView',
    'LogEntryView',
    'MatchView',
    'OpportunityView',
    'PreviewRowView',
    'PreviewTotalsView',
    'PreviewView',
    'RecollectRequest',
    'RevisionView',
    'RunCountsView',
    'RunDetailView',
    'RunView',
    'EditRequest',
    'EditView',
    'EventOperationRequest',
    'SendRequest',
    'UnmatchedTitleRequest',
    'SentOpportunityView',
    'SentShiftView',
    'SkippedShiftView',
    'UncollectedEventView',
    'UncollectedGroupView',
    'UnmatchedTitleView',
    'WindowRequest',
    'WindowView',
    'already_sent',
    'already_working',
    'blocked_message',
    'has_moved',
    'key_used_differently',
    'no_such_job',
    'no_such_run',
    'not_interrupted',
    'previewed',
    'replay',
    'run_is_sent',
    'run_was_sent',
    'edited',
    'KeyedWrite',
    'keyed_write',
    'reverted',
    'sealed',
    'WriteRefusals',
    'replayed',
    'resumable',
    'sendable',
    'send_in_flight',
    'shift_count_moved',
    'still_collecting',
    'to_calendar_credential_view',
    'to_config_view',
    'to_credential_view',
    'to_detail_view',
    'to_edit_view',
    'to_job_view',
    'to_operations',
    'to_preview_view',
    'to_revision_views',
    'to_run_view',
    'to_sent_views',
    'to_uncollected_views',
    'to_unmatched_title_views',
    'to_unmatched_view',
    'sent_and_kept',
    'why_not_change',
    'why_not_delete',
    'why_not_recollect',
    'why_not_resume',
    'why_not_send',
    'why_not_send_run'
]
