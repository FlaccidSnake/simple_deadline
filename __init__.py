# SimpleDeadline — Copyright (C) 2026 <FlaccidSnake>
# Licensed under the GNU General Public License v3.0 (see LICENSE).

from typing import Any

from aqt import gui_hooks, mw
from aqt.qt import QTimer

from .ui import (
    DeadlineDialog,
    hide_reviewer_bar,
    inject_overview_bar,
    render_deck_browser,
    update_reviewer_bar,
)


def _on_deck_options_menu(menu, deck_id: int) -> None:
    menu.addSeparator()
    action = menu.addAction("Set Deadline…")
    action.triggered.connect(lambda _=False, did=deck_id: DeadlineDialog(did).exec())


from .core import get_deck_cfg, set_deck_cfg


def _on_js_message(handled: tuple[bool, Any], message: str, context: Any):
    if message.startswith("sdRename:"):
        try:
            _, did_s, new_name = message.split(":", 2)
            did = int(did_s)
            cfg = get_deck_cfg(did)
            if cfg is not None:
                cleaned = new_name.strip()
                cfg["name"] = cleaned if cleaned else mw.col.decks.name(did)
                set_deck_cfg(did, cfg)
                mw.reset()
        except Exception:
            pass
        return (True, None)

    if message.startswith("sdEdit:"):
        try:
            did = int(message.split(":", 1)[1])
            if mw.col.decks.get(did, default=None):
                QTimer.singleShot(50, lambda d=did: DeadlineDialog(d).exec())
        except Exception:
            pass
        return (True, None)

    if not message.startswith("sdOpen:"):
        return handled
    try:
        did = int(message.split(":", 1)[1])
        if mw.col.decks.get(did, default=None):
            def _go() -> None:
                mw.col.decks.select(did)
                mw.moveToState("overview")
            QTimer.singleShot(100, _go)
    except Exception:
        pass
    return (True, None)


gui_hooks.deck_browser_will_show_options_menu.append(_on_deck_options_menu)
gui_hooks.deck_browser_will_render_content.append(render_deck_browser)
gui_hooks.webview_did_receive_js_message.append(_on_js_message)
gui_hooks.overview_did_refresh.append(inject_overview_bar)
gui_hooks.reviewer_did_show_question.append(update_reviewer_bar)
gui_hooks.reviewer_did_show_answer.append(update_reviewer_bar)
gui_hooks.reviewer_will_end.append(hide_reviewer_bar)