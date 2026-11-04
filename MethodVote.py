from gdo.base.Application import Application
from gdo.base.GDO import GDO
from gdo.base.GDT import GDT
from gdo.base.IPC import IPC
from gdo.base.Method import Method
from gdo.core.GDT_Object import GDT_Object
from gdo.date.Time import Time
from gdo.vote.WithVotes import WithVotes


class MethodVote(WithVotes, Method):

    def gdo_transactional(self) -> bool:
        return True

    def gdo_parameters(self) -> list[GDT]:
        table = self.gdo_votes_table()
        return [
            table.column('vote_reason').copy_as('reason'),
            table.column('vote_score').copy_as('score').initial(str(table.gdo_max_vote_score())),
            GDT_Object('id').not_null().table(self.gdo_vote_object_table()),
        ]

    def get_vote_object(self) -> GDO|WithVotes:
        return self.param_value('id')

    async def gdo_execute(self):
        obj = self.get_vote_object()
        klass = self.gdo_votes_table()
        # Serialize votes for the same item, including the first vote when no
        # existing vote row is available to lock.
        obj.table().select().where(obj.pk_where()).for_update().exec().fetch_object()
        previous = (klass.table().select()
                    .where(f"vote_item={int(obj.get_id())}")
                    .where(f"vote_creator={int(self._env_user.get_id())}")
                    .order('vote_created DESC, vote_id DESC').first().for_update()
                    .exec().fetch_object())
        cooldown = klass.gdo_vote_cooldown()
        now_ms = int(Time.get_time() * 1000)
        if previous and (cooldown <= 0 or
                         now_ms - round(Time.get_time(previous.gdo_val('vote_created')) * 1000) < cooldown * 1000):
            return self.err('err_already_liked')
        vote = klass.blank({
            'vote_item': obj.get_id(),
            'vote_score': self.param_val('score'),
            'vote_reason': self.param_val('reason'),
        }).insert()
        obj.recalculate_votes()
        await Application.EVENTS.publish('vote_casted', obj, vote)
        return self.msg('msg_vote_voted', (obj.render_name(), obj.get_votes_total(), obj.get_votes_score(), klass.table().gdo_max_vote_score()))
