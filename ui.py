# SimpleDeadline — Copyright (C) 2026 <FlaccidSnake>
# Licensed under the GNU General Public License v3.0 (see LICENSE).

from __future__ import annotations

import html
from typing import Optional

from aqt import mw
from aqt.qt import (
    QCheckBox,
    QDate,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QFormLayout,
    QLineEdit,
    QProgressBar,
    QSizePolicy,
    QSpinBox,
    Qt,
    QVBoxLayout,
    QWidget,
)

from .core import (
    all_progress,
    compute_progress,
    delete_deck_cfg,
    find_nearest_deadline_did,
    get_deck_cfg,
    load_cfg,
    set_deck_cfg,
)

_DOCK: Optional[QDockWidget] = None
_BAR: Optional[QProgressBar] = None


# -------------------------
# Settings dialog
# -------------------------
class DeadlineDialog(QDialog):
    def __init__(self, deck_id: int, parent=None) -> None:
        super().__init__(parent or mw)
        self.deck_id = deck_id
        deck_name = mw.col.decks.name(deck_id)
        existing = get_deck_cfg(deck_id) or {}

        self.setWindowTitle(f"Deadline — {deck_name}")
        self.setMinimumWidth(500)
        self.setMinimumHeight(340)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 18)
        layout.setSpacing(14)

        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(12)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self.enabled_cb = QCheckBox("Enable deadline")
        self.enabled_cb.setChecked(bool(existing.get("enabled", True)))
        form.addRow(self.enabled_cb)

        self.name_edit = QLineEdit(existing.get("name", deck_name))
        self.name_edit.setPlaceholderText(deck_name)
        self.name_edit.setMinimumHeight(30)
        form.addRow("Label (blank = deck name):", self.name_edit)

        self.deadline_edit = QDateEdit()
        self.deadline_edit.setCalendarPopup(True)
        self.deadline_edit.setDisplayFormat("yyyy-MM-dd")
        self.deadline_edit.setMinimumHeight(30)
        qd = QDate.fromString(existing.get("deadline", ""), "yyyy-MM-dd")
        self.deadline_edit.setDate(qd if qd.isValid() else QDate.currentDate().addDays(14))
        form.addRow("Deadline:", self.deadline_edit)

        self.cutoff_spin = QSpinBox()
        self.cutoff_spin.setRange(-365, -1)
        self.cutoff_spin.setValue(int(existing.get("cutoff_offset", -3)))
        self.cutoff_spin.setSuffix(" days before")
        self.cutoff_spin.setMinimumHeight(30)
        form.addRow("New-card cutoff:", self.cutoff_spin)

        self.override_spin = QSpinBox()
        self.override_spin.setRange(0, 10000)
        self.override_spin.setValue(int(existing.get("daily_override", 0)))
        self.override_spin.setSuffix(" (0 = auto)")
        self.override_spin.setMinimumHeight(30)
        form.addRow("Daily override:", self.override_spin)

        self.skip_weekends_cb = QCheckBox("Skip weekends")
        self.skip_weekends_cb.setChecked(bool(existing.get("skip_weekends", False)))
        form.addRow(self.skip_weekends_cb)

        layout.addLayout(form)
        layout.addStretch(1)

        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        clear_btn = btns.addButton("Remove", QDialogButtonBox.ButtonRole.DestructiveRole)
        clear_btn.clicked.connect(self._remove)
        btns.accepted.connect(self._save)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _remove(self) -> None:
        delete_deck_cfg(self.deck_id)
        mw.reset()
        self.accept()

    def _save(self) -> None:
        cleaned = self.name_edit.text().strip()
        set_deck_cfg(
            self.deck_id,
            {
                "enabled": self.enabled_cb.isChecked(),
                "name": cleaned if cleaned else mw.col.decks.name(self.deck_id),
                "deadline": self.deadline_edit.date().toString("yyyy-MM-dd"),
                "cutoff_offset": self.cutoff_spin.value(),
                "daily_override": self.override_spin.value(),
                "skip_weekends": self.skip_weekends_cb.isChecked(),
                "skip_dates": (get_deck_cfg(self.deck_id) or {}).get("skip_dates", []),
            },
        )
        mw.reset()
        self.accept()


# -------------------------
# Deck browser summary block
# -------------------------
def render_deck_browser(deck_browser, content) -> None:
    if getattr(mw, "state", "") != "deckBrowser":
        return
    items = all_progress()
    if not items:
        return

    rows = []
    for p in items:
        badge_bg = "#22c55e" if not p.is_behind else "#ef4444"
        badge_txt = "REST" if p.phase == "REST" else ("BEHIND" if p.is_behind else "ON TRACK")
        if p.phase == "REST":
            badge_bg = "#64748b"
        due_txt = "Overdue" if p.days_left < 0 else ("Today" if p.days_left == 0 else f"in {p.days_left}d")
        safe_name = html.escape(p.name, quote=True)

        rows.append(
            f"<div style='display:flex;justify-content:space-between;align-items:center;"
            f"     padding:8px 12px;margin:4px 0;border-radius:10px;background:rgba(128,128,128,0.12);'>"
            f"  <div style='text-align:left;min-width:0;flex:1;margin-right:10px;'>"
            f"    <div style='display:flex;align-items:center;gap:6px;'>"
            f"      <a href='#' class='sd-name' data-did='{p.deck_id}' title='Open deck' "
            f"         onclick='pycmd(\"sdOpen:{p.deck_id}\");return false;' "
            f"         style='font-weight:700;color:inherit;text-decoration:none;cursor:pointer;'>"
            f"        {safe_name}</a>"
            f"      <span title='Rename deadline' "
            f"            onclick='sdStartRename({p.deck_id})' "
            f"            style='font-size:12px;opacity:0.55;cursor:pointer;user-select:none;'>✎</span>"
            f"      <span title='Edit deadline settings' "
            f"            onclick='pycmd(\"sdEdit:{p.deck_id}\");' "
            f"            style='font-size:12px;opacity:0.55;cursor:pointer;user-select:none;'>⚙</span>"
            f"    </div>"
            f"    <div style='font-size:11px;opacity:0.75;'>"
            f"      {due_txt} • {p.phase} • Today {p.done_today}/{p.target_today}"
            f"    </div>"
            f"  </div>"
            f"  <div style='display:flex;align-items:center;gap:8px;flex-shrink:0;'>"
            f"    <span style='font-size:12px;font-weight:700;'>{int(p.total_pct * 100)}%</span>"
            f"    <span style='font-size:10px;font-weight:700;padding:2px 8px;border-radius:999px;"
            f"          background:{badge_bg};color:#fff;'>{badge_txt}</span>"
            f"  </div>"
            f"</div>"
        )

    js = """
    <script>
    function sdStartRename(deckId) {
      const link = document.querySelector('.sd-name[data-did="' + deckId + '"]');
      if (!link || link.dataset.editing === '1') return;
      link.dataset.editing = '1';

      const orig = link.textContent.trim();
      const input = document.createElement('input');
      input.type = 'text';
      input.value = orig;
      input.style.cssText = 'font:inherit;font-weight:700;width:240px;max-width:75%;'
        + 'padding:1px 4px;border-radius:4px;border:1px solid rgba(128,128,128,0.6);'
        + 'background:rgba(0,0,0,0.18);color:inherit;';

      let done = false;
      function finish(save) {
        if (done) return;
        done = true;
        const val = input.value.trim();
        link.dataset.editing = '0';
        if (save && val !== orig) {
          pycmd('sdRename:' + deckId + ':' + val);
        } else {
          input.replaceWith(link);
          link.textContent = orig;
        }
      }

      input.addEventListener('keydown', function(e) {
        if (e.key === 'Enter') { e.preventDefault(); finish(true); }
        else if (e.key === 'Escape') { e.preventDefault(); finish(false); }
      });
      input.addEventListener('blur', function() { finish(true); });

      link.replaceWith(input);
      input.focus();
      input.select();
    }
    </script>
    """

    block = (
        js
        + "<div style='max-width:560px;margin:12px auto;'>"
        + "".join(rows)
        + "</div>"
    )
    content.stats = block + (content.stats or "")


# -------------------------
# Overview bar
# -------------------------
def inject_overview_bar(overview) -> None:
    if not load_cfg().get("show_overview_bar", True):
        return
    did = find_nearest_deadline_did(mw.col.decks.current()["id"])
    p = compute_progress(did) if did else None
    if not p:
        overview.web.eval("var n=document.getElementById('sd-overview-bar');if(n)n.remove();")
        return

    pct = int(p.today_pct * 100)
    color = "#22c55e" if not p.is_behind else "#3b82f6"
    bar_html = (
        f"<div id='sd-overview-bar' style='max-width:520px;margin:14px auto;padding:10px 14px;"
        f"border-radius:10px;background:rgba(128,128,128,0.14);font-size:12px;'>"
        f"  <div style='display:flex;justify-content:space-between;margin-bottom:6px;'>"
        f"    <b>{html.escape(p.name)}</b>"
        f"    <span>{p.done_today}/{p.target_today} ({pct}%) • {p.phase}</span>"
        f"  </div>"
        f"  <div style='height:10px;border-radius:999px;background:rgba(255,255,255,0.12);overflow:hidden;'>"
        f"    <div style='height:100%;width:{pct}%;background:{color};'></div>"
        f"  </div>"
        f"</div>"
    )
    js = (
        "(function(){"
        "var old=document.getElementById('sd-overview-bar');if(old)old.remove();"
        f"var d=document.createElement('div');d.innerHTML=`{bar_html}`;"
        "document.body.appendChild(d.firstElementChild);"
        "})();"
    )
    overview.web.eval(js)


# -------------------------
# Reviewer bottom bar
# -------------------------
def _ensure_bar() -> QProgressBar:
    global _DOCK, _BAR
    if _BAR is not None:
        return _BAR

    dock = QDockWidget(mw)
    dock.setObjectName("simpleDeadlineDock")
    dock.setTitleBarWidget(QWidget())
    dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
    dock.setAllowedAreas(Qt.DockWidgetArea.BottomDockWidgetArea)

    bar = QProgressBar()
    bar.setMinimum(0)
    bar.setMaximum(100)
    bar.setFixedHeight(14)
    bar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    bar.setStyleSheet(
        "QProgressBar { border:0; background:rgba(128,128,128,0.2); font-size:10px; text-align:center; }"
        "QProgressBar::chunk { background:#22c55e; }"
    )

    container = QWidget()
    lay = QVBoxLayout(container)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(bar)
    dock.setWidget(container)
    mw.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
    dock.hide()

    _DOCK, _BAR = dock, bar
    return bar


def update_reviewer_bar(*_args) -> None:
    if not mw.col or not load_cfg().get("show_reviewer_bar", True):
        if _DOCK:
            _DOCK.hide()
        return
    did = find_nearest_deadline_did(mw.col.decks.current()["id"])
    p = compute_progress(did) if did else None
    if not p:
        if _DOCK:
            _DOCK.hide()
        return

    bar = _ensure_bar()
    pct = int(p.today_pct * 100)
    bar.setValue(pct)
    bar.setFormat(f"{p.name}: {p.done_today}/{p.target_today} ({pct}%)")
    bar.setToolTip(f"{p.phase} • Deadline {p.deadline.isoformat()}")
    _DOCK.show()


def hide_reviewer_bar(*_args) -> None:
    if _DOCK:
        _DOCK.hide()