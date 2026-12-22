# SimpleDeadline — Copyright (C) 2026 <FlaccidSnake>
# Licensed under the GNU General Public License v3.0 (see LICENSE).

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional

from aqt import mw

CFG_KEY = "simple_deadline_cfg"


# -------------------------
# Config helpers
# -------------------------
def load_cfg() -> dict:
    cfg = mw.col.get_config(CFG_KEY, default=None) or {}
    if not isinstance(cfg, dict):
        cfg = {}
    cfg.setdefault("deadlines", {})
    cfg.setdefault("show_overview_bar", True)
    cfg.setdefault("show_reviewer_bar", True)
    return cfg


def save_cfg(cfg: dict) -> None:
    mw.col.set_config(CFG_KEY, cfg)


def get_deck_cfg(deck_id: int) -> Optional[dict]:
    return load_cfg()["deadlines"].get(str(deck_id))


def set_deck_cfg(deck_id: int, data: dict) -> None:
    cfg = load_cfg()
    cfg["deadlines"][str(deck_id)] = data
    save_cfg(cfg)


def delete_deck_cfg(deck_id: int) -> None:
    cfg = load_cfg()
    cfg["deadlines"].pop(str(deck_id), None)
    save_cfg(cfg)


# -------------------------
# Deck hierarchy helpers
# -------------------------
def deck_and_children_sql(deck_id: int) -> str:
    ids = [child[1] for child in mw.col.decks.children(deck_id)]
    ids.append(deck_id)
    return "(" + ", ".join(str(int(i)) for i in ids) + ")"


def find_nearest_deadline_did(start_did: int) -> Optional[int]:
    """Return the nearest enabled deadline deck id (self or closest ancestor)."""
    cfg = load_cfg()["deadlines"]
    cur = cfg.get(str(start_did))
    if cur and cur.get("enabled", False):
        return start_did

    # parents() returns top-level first, so iterate reversed for nearest ancestor
    try:
        parents = mw.col.decks.parents(start_did) or []
        for p in reversed(parents):
            pid = p.get("id") if isinstance(p, dict) else None
            if pid and cfg.get(str(pid), {}).get("enabled", False):
                return int(pid)
        return None
    except Exception:
        pass

    # Fallback: name split using id_for_name (never creates phantom decks)
    full_name = mw.col.decks.name(start_did) or ""
    parts = full_name.split("::")
    for i in range(len(parts) - 1, 0, -1):
        pid = mw.col.decks.id_for_name("::".join(parts[:i]))
        if pid and cfg.get(str(pid), {}).get("enabled", False):
            return int(pid)
    return None


# -------------------------
# Date / skip-day helpers
# -------------------------
def parse_date(s: str, fallback: date) -> date:
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return fallback


def is_skip_day(d: date, skip_weekends: bool, skip_dates: set[date]) -> bool:
    if skip_weekends and d.weekday() >= 5:
        return True
    return d in skip_dates


def count_study_days(start_incl: date, end_excl: date, skip_weekends: bool, skip_dates: set[date]) -> int:
    d = start_incl
    n = 0
    while d < end_excl:
        if not is_skip_day(d, skip_weekends, skip_dates):
            n += 1
        d += timedelta(days=1)
    return n


def today_epoch_ms_range() -> tuple[int, int]:
    """Use Anki's 4 AM rollover heuristic (matches collection day boundary)."""
    now = datetime.now()
    day_start = datetime.combine(now.date(), datetime.min.time()) + timedelta(hours=4)
    if now < day_start:
        day_start -= timedelta(days=1)
    day_end = day_start + timedelta(days=1)
    return int(day_start.timestamp() * 1000), int(day_end.timestamp() * 1000)


# -------------------------
# Stats computation
# -------------------------
@dataclass
class DeckProgress:
    deck_id: int
    name: str
    deadline: date
    cutoff: date
    days_left: int
    phase: str  # "NEW" | "REVIEW" | "REST"
    new_count: int
    young_count: int
    mature_count: int
    done_today: int
    target_today: int
    total_pct: float  # 0.0 .. 1.0
    today_pct: float  # 0.0 .. 1.0
    is_behind: bool


def _card_counts(deck_id: int) -> tuple[int, int, int]:
    """Return (mature, young, new), including cards currently in filtered decks."""
    ids = deck_and_children_sql(deck_id)
    row = mw.col.db.first(f"""
        SELECT
            SUM(CASE WHEN queue >= 0 AND type = 2 AND ivl >= 21 THEN 1 ELSE 0 END),
            SUM(CASE WHEN queue >= 0 AND ((type = 2 AND ivl < 21) OR type IN (1, 3)) THEN 1 ELSE 0 END),
            SUM(CASE WHEN queue >= 0 AND type = 0 THEN 1 ELSE 0 END)
        FROM cards
        WHERE (did IN {ids} OR odid IN {ids})
    """)
    if not row:
        return 0, 0, 0
    return int(row[0] or 0), int(row[1] or 0), int(row[2] or 0)


def _new_started_today(deck_id: int) -> int:
    ids = deck_and_children_sql(deck_id)
    start_ms, end_ms = today_epoch_ms_range()
    return int(mw.col.db.scalar(f"""
        SELECT COUNT(*) FROM (
            SELECT cid FROM revlog
            WHERE cid IN (SELECT id FROM cards WHERE did IN {ids} OR odid IN {ids})
            GROUP BY cid
            HAVING MIN(id) >= {start_ms} AND MIN(id) < {end_ms}
        )
    """) or 0)


def _reviews_today(deck_id: int) -> int:
    ids = deck_and_children_sql(deck_id)
    start_ms, end_ms = today_epoch_ms_range()
    return int(mw.col.db.scalar(f"""
        SELECT COUNT(DISTINCT cid) FROM revlog
        WHERE id >= {start_ms} AND id < {end_ms}
          AND cid IN (SELECT id FROM cards WHERE did IN {ids} OR odid IN {ids})
    """) or 0)


def compute_progress(deck_id: int) -> Optional[DeckProgress]:
    cfg = get_deck_cfg(deck_id)
    if not cfg or not cfg.get("enabled", False):
        return None
    if not mw.col.decks.get(deck_id, default=None):
        return None

    today = date.today()
    deadline = parse_date(cfg.get("deadline", ""), today + timedelta(days=7))
    cutoff_offset = int(cfg.get("cutoff_offset", -3))
    cutoff = deadline + timedelta(days=cutoff_offset)
    skip_weekends = bool(cfg.get("skip_weekends", False))
    skip_dates = {parse_date(s, today) for s in cfg.get("skip_dates", []) if s}

    mature, young, new = _card_counts(deck_id)
    denom = mature + young + new
    total_pct = 0.0
    if denom > 0:
        total_pct = (0.67 + 0.33 * (mature / denom)) if new == 0 else (0.67 * ((mature + young) / denom))
    total_pct = max(0.0, min(1.0, total_pct))

    today_is_skip = is_skip_day(today, skip_weekends, skip_dates)
    learning_phase = (today < cutoff) and (new > 0)

    if today_is_skip:
        phase = "REST"
        done_today = _new_started_today(deck_id) if learning_phase else _reviews_today(deck_id)
        target_today = 0
    elif learning_phase:
        phase = "NEW"
        done_today = _new_started_today(deck_id)
        days_rem = max(count_study_days(today, cutoff, skip_weekends, skip_dates), 1)
        target_today = math.ceil((new + done_today) / days_rem)
    else:
        phase = "REVIEW"
        done_today = _reviews_today(deck_id)
        days_rem = max(count_study_days(today, deadline, skip_weekends, skip_dates), 1)
        target_today = math.ceil((young + new + done_today) / days_rem)

    override = int(cfg.get("daily_override", 0) or 0)
    if override > 0 and not today_is_skip:
        target_today = override

    if target_today <= 0:
        today_pct = 0.0 if today_is_skip else (1.0 if done_today > 0 else 0.0)
        is_behind = False
    else:
        today_pct = min(done_today / target_today, 1.0)
        is_behind = done_today < target_today

    return DeckProgress(
        deck_id=deck_id,
        name=cfg.get("name") or mw.col.decks.name(deck_id),
        deadline=deadline,
        cutoff=cutoff,
        days_left=(deadline - today).days,
        phase=phase,
        new_count=new,
        young_count=young,
        mature_count=mature,
        done_today=done_today,
        target_today=target_today,
        total_pct=total_pct,
        today_pct=today_pct,
        is_behind=is_behind,
    )


def all_progress() -> list[DeckProgress]:
    out: list[DeckProgress] = []
    for k, v in load_cfg()["deadlines"].items():
        if v.get("enabled"):
            try:
                p = compute_progress(int(k))
                if p:
                    out.append(p)
            except Exception:
                import traceback
                traceback.print_exc()
    out.sort(key=lambda x: x.days_left)
    return out