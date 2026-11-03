"""Group posts into numbered events: batches -> group_batch -> repair -> merge pass -> ids.

Shared by full builds and by the second phase of incremental builds."""
from __future__ import annotations
import logging

from twmemokit.llm_tasks import Pending
from twmemokit.timeline_llm import FATAL_ERRORS, Truncated, group_batch, merge_candidates
from twmemokit.timeline_model import Event
from twmemokit.timeline_select import PostInput, batches
from twmemokit.timeline_validate import assign_ids, merge_groups, repair
from twmemokit.timeline_views import View, city_view

log = logging.getLogger("twmemokit.timeline")
RETRY_REASON = "分組失敗,下次更新會重試"


def _group(city: str, batch: list[PostInput], client, model: str, view: View
           ) -> tuple[list[dict], set[str]]:
    """Raw events for one batch and the ids of posts whose grouping failed.

    A truncated reply splits the batch in half; a single post that is still truncated is left
    to repair() as a single-post event. Fatal API errors propagate."""
    try:
        return group_batch(view.title, batch, client, model, with_lane=view.is_city), set()
    except FATAL_ERRORS:
        raise
    except Truncated:
        if len(batch) == 1:
            log.warning("%s: post %s alone exceeds the output limit; kept as a single event",
                        city, batch[0].post_id)
            return [], set()
        mid = len(batch) // 2
        log.info("%s: batch of %d truncated; splitting", city, len(batch))
        raw_a, failed_a = _group(city, batch[:mid], client, model, view)
        raw_b, failed_b = _group(city, batch[mid:], client, model, view)
        return raw_a + raw_b, failed_a | failed_b
    except Exception as e:                         # noqa: BLE001 - keep posts as single events
        log.warning("%s: batch of %d post(s) failed (%s); kept as single events for now",
                    city, len(batch), e)
        return [], {p.post_id for p in batch}


def group_posts(city: str, posts: list[PostInput], client, model: str,
                existing_ids: list[str] | None = None, view: View | None = None
                ) -> tuple[list[Event], set[str]]:
    """Numbered events covering every post once, plus the ids of posts whose batch failed.

    Failed posts are single-post events flagged uncertain; callers should not record them as
    processed so the next run regroups them. `city` names the timeline in logs; `view` (default:
    the city's) sets the prompt subject, lanes and event id prefix."""
    view = view or city_view(city)
    raw: list[dict] = []
    failed: set[str] = set()
    waiting: list[str] = []                     # Claude Code mode: batches not answered yet
    todo = batches(posts)
    for n, batch in enumerate(todo, 1):
        log.info("%s: batch %d/%d (%s, %d post(s))…", city, n, len(todo),
                 batch[0].hint or "未分類", len(batch))
        try:
            batch_raw, batch_failed = _group(city, batch, client, model, view)
        except Pending as p:                    # write every batch's task before stopping
            waiting += p.ids
            continue
        log.info("%s: batch %d/%d -> %d event(s)%s", city, n, len(todo), len(batch_raw),
                 f", {len(batch_failed)} failed" if batch_failed else "")
        raw += batch_raw
        failed |= batch_failed
    if waiting:
        raise Pending(waiting)
    events = repair(raw, posts, view)
    pending = [e for e in events if failed.intersection(e.post_ids)]
    grouped = [e for e in events if not failed.intersection(e.post_ids)]
    for n, e in enumerate(grouped):
        e.id = f"tmp-{n}"
    if len(grouped) > 1:
        log.info("%s: merge pass over %d event(s)…", city, len(grouped))
        try:
            grouped = merge_groups(grouped, merge_candidates(grouped, client, model))
            log.info("%s: merge pass -> %d event(s)", city, len(grouped))
        except FATAL_ERRORS:
            raise
        except Exception as e:                     # noqa: BLE001 - merging is best-effort
            log.warning("%s: merge pass failed (%s); events left unmerged", city, e)
    for e in pending:
        e.uncertain, e.uncertain_reason = True, RETRY_REASON
    events = grouped + pending
    assign_ids(view.id_prefix, events, existing_ids)
    return events, failed
