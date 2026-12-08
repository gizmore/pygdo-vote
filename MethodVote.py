from gdo.base.Application import Application
from gdo.base.GDO import GDO
from gdo.base.GDT import GDT
from gdo.base.GDT_RawResponse import GDT_RawResponse
from gdo.base.Method import Method
from gdo.base.Trans import t
from gdo.core.GDT_Object import GDT_Object
from gdo.date.Time import Time
from gdo.form.GDT_CSRF import GDT_CSRF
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

    def gdo_web_vote_return(self, obj: GDO | WithVotes) -> str | None:
        return None

    @staticmethod
    def wants_json() -> bool:
        if not Application.IS_HTTP:
            return False
        env = Application.storage('environ', {})
        accept = env.get('HTTP_ACCEPT') or env.get('headers', {}).get('accept', '')
        return any(part.split(';', 1)[0].strip().lower() == 'application/json' for part in accept.split(','))

    def vote_error(self, ajax, status, key, *, rotate_token=False):
        if ajax:
            data = {'ok': False, 'message': t(key)}
            if rotate_token:
                data['csrf'] = GDT_CSRF().generate_token()
            return GDT_RawResponse.json(data, status=status)
        Application.status(status)
        return self.err(key)

    async def gdo_execute(self):
        ajax = self.wants_json()
        if Application.IS_HTTP:
            if Application.get_request_method() != 'POST':
                Application.header('Allow', 'POST')
                return self.vote_error(ajax, '405 Method Not Allowed', 'err_vote_post')
            if not (self._env_user.is_authenticated() and self._env_user.is_persisted()):
                return self.vote_error(ajax, '403 Forbidden', 'err_permissions')
            token = self._raw_args.get_val('csrf')
            token = token[0] if isinstance(token, list) and len(token) == 1 else token
            if not isinstance(token, str) or not GDT_CSRF().validate(token):
                return self.vote_error(ajax, '403 Forbidden', 'err_csrf')
        obj = self.get_vote_object()
        destination = self.gdo_web_vote_return(obj) if Application.IS_HTTP and not ajax else None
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
            if ajax:
                return self.vote_error(True, '409 Conflict', 'err_already_liked', rotate_token=True)
            return self.redirect_err(destination, 'err_already_liked') if destination else self.err('err_already_liked')
        vote = klass.blank({
            'vote_item': obj.get_id(),
            'vote_score': self.param_val('score'),
            'vote_reason': self.param_val('reason'),
        }).insert()
        obj.recalculate_votes()
        await Application.EVENTS.publish('vote_casted', obj, vote)
        details = (obj.render_name(), obj.get_votes_total(), obj.get_votes_score(), klass.table().gdo_max_vote_score())
        if ajax:
            return GDT_RawResponse.json({'ok': True, 'message': t('msg_vote_voted', details),
                                         'votes': details[1], 'score': details[2], 'maximum': details[3],
                                         'csrf': GDT_CSRF().generate_token()})
        return self.redirect_msg(destination, 'msg_vote_voted', details) if destination else self.msg('msg_vote_voted', details)
