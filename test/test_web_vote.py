import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from gdo.base.Application import Application
from gdo.base.Render import Mode
from gdo.vote.GDT_VoteButtons import GDT_VoteButtons
from gdo.vote.MethodVote import MethodVote


class VoteButtonsTest(unittest.TestCase):
    def test_buttons_share_one_page_token_and_use_configured_scores(self):
        item = MagicMock()
        item.get_id.return_value = 7
        item.gdo_votes_table.return_value.gdo_min_vote_score.return_value = 2
        item.gdo_votes_table.return_value.gdo_max_vote_score.return_value = 4
        with (patch.object(Application, 'IS_HTTP', True),
              patch.object(Application, 'get_current_user', return_value=MagicMock()),
              patch.object(Application, 'storage', return_value={}),
              patch('gdo.vote.GDT_VoteButtons.GDT_CSRF.generate_token', return_value='token') as mint,
              patch('gdo.vote.GDT_VoteButtons.t', side_effect=lambda key, args=None: key)):
            html = GDT_VoteButtons('/vote?a=1&b=2', item).render_html()
            GDT_VoteButtons('/vote', item).render_html()
        mint.assert_called_once()
        self.assertIn('method="post"', html)
        self.assertIn('action="/vote?a=1&amp;b=2"', html)
        self.assertIn('name="id" value="7"', html)
        self.assertIn('name="csrf" value="token"', html)
        self.assertNotIn('name="score" value="1"', html)
        for score in (2, 3, 4):
            self.assertIn(f'name="score" value="{score}"', html)

    def test_guest_gets_no_form_or_token(self):
        user = MagicMock()
        user.is_authenticated.return_value = False
        with (patch.object(Application, 'IS_HTTP', True),
              patch.object(Application, 'get_current_user', return_value=user),
              patch('gdo.vote.GDT_VoteButtons.GDT_CSRF.generate_token') as mint):
            self.assertEqual('', GDT_VoteButtons('/vote', MagicMock()).render_html())
        mint.assert_not_called()


class WebVoteTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        Application.mode(Mode.render_html)
        self.method = MethodVote()
        self.method._env_user = MagicMock()
        self.method._raw_args = MagicMock()
        self.method._raw_args.get_val.return_value = ['token']
        self.method.get_vote_object = MagicMock()
        self.method.err = MagicMock()
        self.method.msg = MagicMock()
        self.method.redirect_msg = MagicMock()
        self.enterContext(patch.object(Application, 'IS_HTTP', True))
        self.status = self.enterContext(patch.object(Application, 'status'))
        self.enterContext(patch.object(Application, 'header'))
        self.verb = self.enterContext(patch.object(Application, 'get_request_method', return_value='POST'))
        self.csrf = self.enterContext(patch('gdo.vote.MethodVote.GDT_CSRF.validate', return_value=True))

    async def test_get_guest_and_invalid_token_never_resolve_the_vote_target(self):
        self.verb.return_value = 'GET'
        await self.method.gdo_execute()
        self.status.assert_called_with('405 Method Not Allowed')
        self.verb.return_value = 'POST'
        self.method._env_user.is_authenticated.return_value = False
        await self.method.gdo_execute()
        self.status.assert_called_with('403 Forbidden')
        self.method._env_user.is_authenticated.return_value = True
        self.csrf.return_value = False
        await self.method.gdo_execute()
        self.status.assert_called_with('403 Forbidden')
        self.method.get_vote_object.assert_not_called()

    async def test_valid_vote_uses_existing_vote_flow_and_redirects(self):
        obj = self.method.get_vote_object.return_value
        obj.get_id.return_value = '7'
        self.method._env_user.get_id.return_value = '2'
        self.method.gdo_web_vote_return = MagicMock(return_value='/list.html')
        self.method.gdo_votes_table = MagicMock()
        table = self.method.gdo_votes_table.return_value
        query = table.table.return_value.select.return_value
        query.where.return_value = query
        query.order.return_value = query
        query.first.return_value = query
        query.for_update.return_value = query
        query.exec.return_value.fetch_object.return_value = None
        self.method.param_val = MagicMock(side_effect={'score': '3', 'reason': None}.get)
        publish = AsyncMock()
        with patch.object(Application, 'EVENTS', MagicMock(publish=publish), create=True):
            await self.method.gdo_execute()
        self.csrf.assert_called_once_with('token')
        table.blank.assert_called_once_with({'vote_item': '7', 'vote_score': '3', 'vote_reason': None})
        obj.recalculate_votes.assert_called_once()
        publish.assert_awaited_once()
        self.assertEqual('/list.html', self.method.redirect_msg.call_args.args[0])
