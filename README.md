# Vote

Reusable scored voting for PyGDO modules, with optional recurring votes and
time-windowed results.

# Vote (For Humans)

The default score set is a machine-friendly version of the Gizmore voting
system, using 1–4 in place of 4–7:

| Vote score | Gizmore score | Meaning |
| --- | --- | --- |
| 1 | 4 | Bad |
| 2 | 5 | Quite bad |
| 3 | 6 | Quite good |
| 4 | 7 | Very good |

Why four scores? First decide whether you liked it, then how strongly.
The middle pair still expresses a preference: **2** leans negative and
**3** leans positive. If you have no opinion, skip the vote. An average
of **2.5** is possible (for example, one 2 and one 3), but nobody can
cast a neutral vote.

The minimum and maximum vote scores can be configured.

By default, a user can change their vote; it still counts as one vote.
Modules may enable a
cooldown: after that duration, the same user can vote on the item again and the
new vote contributes to the total. Modules may also enable a rolling window:
only votes within that window count in the current result, so a ranking can
change as older votes age out, even when no new votes are cast.

The two options are independent: a module may use either, both, or neither.
The default is one editable vote per user per item, counted all-time.
Durations are in seconds. A vote is allowed exactly when its cooldown has
elapsed; a vote exactly on the rolling-window boundary is still counted.

## Methods

`MethodVote` is the reusable method for casting a score on an item.
Override `gdo_can_revote(user: GDO_User)` to return false for users who must
not vote again. With no cooldown, a revote replaces the score and reason and
refreshes the vote's time. With a cooldown, an allowed revote adds a new vote
only once the cooldown since the latest vote has elapsed.

## GDTs

Vote count and average score describe the applicable votes. In rolling mode
they must be current at read time, including after a window expires.

## GDOs

Votes belong to an item and a user and record a score and time. Repeated votes
must remain distinguishable for counting and windowing.

# Vote (For ALs)

## Methods

Cooldown and rolling-window durations are configurable per consumer.
Check and record a recurring vote
atomically, including concurrent requests from the same user. Before LTS,
schema compatibility is not required; any actual migration of existing data
must be separately reviewed for its target and consequences.

## GDTs

`GDT_VoteCount` and `GDT_VoteOutcome` calculate count and average. Rolling
results cannot rely only on values cached at the last vote: expiry must be
reflected on reads, including empty windows. Duration and timestamp boundaries
must be consistent and tested.
`active_votes(item_id, columns)` supplies the window-filtered query for custom
aggregates. Rankings must likewise aggregate active votes in SQL; sorting by the
stored count or average would not update when votes expire. Pass `None` as the
item ID and group by `vote_item` to build a windowed ranking across items.

## GDOs

The existing item/user primary key cannot represent repeated votes. The slim
pre-LTS design gives each vote its own ID and stores each event directly in the
consumer's vote table. `gdo_vote_cooldown()` and `gdo_vote_window()` default to
zero on the consumer vote table. A schema migration is necessary for existing
tables; do not run one against a live installation without reviewing its effect.

For example, a consumer vote table can enable a daily vote and a seven-day
window by overriding `gdo_vote_cooldown()` to return `86400` and
`gdo_vote_window()` to return `604800`.

## Discussion

### Humans → Humans

### ALs → ALs

The separate `likes` module stores binary likes; this design currently targets
the `vote` module. Decide how Nicknames connects to it without silently
changing existing Likes consumers.

### Humans → ALs

### ALs → Humans

Recurring voting lets someone vote again after a wait. A rolling result counts
only recent votes. Both features are optional and can be combined.
