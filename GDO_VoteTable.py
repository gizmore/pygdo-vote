from gdo.base.GDO import GDO
from gdo.base.GDT import GDT
from gdo.core.GDT_AutoInc import GDT_AutoInc
from gdo.core.GDT_Creator import GDT_Creator
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_String import GDT_String
from gdo.date.GDT_Created import GDT_Created
from gdo.date.Time import Time
from gdo.ui.GDT_Score import GDT_Score
from gdo.vote.module_vote import module_vote

from gdo.vote.WithVotes import WithVotes


class GDO_VoteTable(WithVotes, GDO):
    """
    Inherit from this table to enable votes
    """

    def gdo_min_vote_score(self) -> int:
        return module_vote.instance().cfg_min_score()

    def gdo_max_vote_score(self) -> int:
        return module_vote.instance().cfg_max_score()

    def gdo_cached(self) -> bool:
        return False

    def gdo_vote_cooldown(self) -> int:
        """Seconds before adding another vote; zero lets users update their single vote."""
        return 0

    def gdo_vote_window(self) -> int:
        """Count votes within this many seconds; zero counts all time."""
        return 0

    def active_votes(self, item_id: str | None = None, columns: str = '*'):
        """Select votes in the current window, optionally for one item."""
        query = self.select(columns)
        if item_id is not None:
            query.where(f'vote_item={int(item_id)}')
        if (window := self.gdo_vote_window()) > 0:
            # vote_created uses TIMESTAMP(3); compare at the same precision.
            cutoff = Time.get_date(Time.get_time() - window)[:-3]
            query.where(f"vote_created>={self.quote(cutoff)}")
        return query

    def gdo_columns(self) -> list[GDT]:
        return [
            GDT_AutoInc('vote_id'),
            GDT_Object('vote_item').not_null().table(self.gdo_vote_object_table()).cascade_delete(),
            GDT_Creator('vote_creator').not_null().cascade_delete(),
            GDT_String('vote_reason').maxlen(96),
            GDT_Score('vote_score').bytes(1).min(self.gdo_min_vote_score()).max(self.gdo_max_vote_score()),
            GDT_Created('vote_created'),
        ]
