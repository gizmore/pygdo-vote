from gdo.base.GDO import GDO
from gdo.base.Trans import t
from gdo.vote.GDT_Stars import GDT_Stars

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from gdo.vote.WithVotes import WithVotes


class GDT_VoteOutcome(GDT_Stars):

    def __init__(self, name: str):
        super().__init__(name)
        self.initial('0')
        self.not_null()

    def gdo(self, gdo: GDO):
        super().gdo(gdo)
        self.min(self.gdo_with_votes().gdo_votes_table().gdo_min_vote_score())
        self.max(self.gdo_with_votes().gdo_votes_table().gdo_max_vote_score())
        return self

    def gdo_with_votes(self) -> 'GDO|WithVotes':
        return self._gdo

    def refresh(self):
        gdo = self.gdo_with_votes()
        average = gdo.gdo_votes_table().active_votes(gdo.get_id(), 'AVG(vote_score)').for_update().exec(False).fetch_val()
        gdo.set_val(self.get_name(), str(round(float(average or 0), 1)))
        return self

    def get_value(self):
        gdo = self.gdo_with_votes()
        if gdo and not gdo._blank and gdo.gdo_votes_table().gdo_vote_window() > 0:
            average = gdo.gdo_votes_table().active_votes(gdo.get_id(), 'AVG(vote_score)').exec(False).fetch_val()
            return round(float(average or 0), 1)
        return super().get_value()

    ##########
    # Render #
    ##########

    def render_txt(self) -> str:
        return t('txt_vote_score', (self.get_value()))
