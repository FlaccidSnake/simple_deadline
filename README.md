# SimpleDeadline

Tracks study deadlines for your Anki decks with a lightweight Deck Browser summary, an Overview progress bar, and a Reviewer bottom progress bar. Cards pulled into filtered decks are still counted toward their original deck's deadline.

## Use-case
I want to schedule decks based on exam dates. This is a simple addon that does that, without freemium features.

## Use

1. On the Deck Browser, click the gear icon next to a deck and choose **Set Deadline…**
2. Set the deadline date, optional custom label (leave blank to use the deck name), new-card cutoff (days before the deadline), optional daily override, and whether to skip weekends, then save.
3. On the Deck Browser summary, click a deadline name to open the deck, click **✎** to rename the deadline inline (without renaming the actual Anki deck), or click **⚙** to edit its deadline settings directly.
4. Study as usual—the Deck Browser shows overall progress and whether you're on track, behind, or on a rest day, while the Overview and Reviewer bars track today's target for the active deck (or its nearest enabled parent deck).

## Notes

* **Two phases:** Before the cutoff date, the target counts new cards started today (**NEW**). After the cutoff (or once no new cards remain), it switches to distinct cards reviewed today (**REVIEW**).
* **Filtered decks:** Cards temporarily moved into filtered/custom study decks are still counted via their original deck (`odid`), so progress and daily counts keep updating.
* **Subdecks:** Subdecks inherit progress bars from the nearest enabled ancestor deadline deck.
* **Day rollover:** Daily review counts use Anki's 4 AM day boundary.
* **Storage & syncing:** Deadlines are saved in your Anki collection config (`simple_deadline_cfg`), so they sync across your devices via AnkiWeb and are not bundled with the add-on. Missing/deleted decks are safely ignored.
* **Removing a deadline:** Click **⚙** on the deadline row (or open **Set Deadline…** from the deck menu) and choose **Remove**.

## Changelog

### v1.0.0

* Initial release