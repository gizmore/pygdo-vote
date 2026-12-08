import json
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from gdo.base.Application import Application
from gdo.base.Render import Mode
from gdo.vote.GDT_VoteButtons import GDT_VoteButtons
from gdo.vote.MethodVote import MethodVote


class VoteButtonsTest(unittest.TestCase):
    def test_vote_json_negotiation_works_with_wsgi_and_asgi_headers(self):
        with patch.object(Application, 'IS_HTTP', True):
            for env in ({'HTTP_ACCEPT': 'application/json'}, {'headers': {'accept': 'text/html, application/json'}}):
                with patch.object(Application, 'storage', return_value=env):
                    self.assertTrue(MethodVote.wants_json())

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

    def fake_vote(self, previous=None):
        self.method.gdo_votes_table = MagicMock()
        table = self.method.gdo_votes_table.return_value
        query = table.table.return_value.select.return_value
        query.where.return_value = query
        query.order.return_value = query
        query.first.return_value = query
        query.for_update.return_value = query
        query.exec.return_value.fetch_object.return_value = previous
        table.gdo_vote_cooldown.return_value = 0
        self.method.param_val = MagicMock(side_effect={'score': '3', 'reason': None}.get)
        obj = self.method.get_vote_object.return_value
        obj.get_id.return_value = '7'
        self.method._env_user.get_id.return_value = '2'
        return obj, table

    async def test_ajax_success_returns_current_score_and_rotates_consumed_token(self):
        obj, table = self.fake_vote()
        obj.render_name.return_value = 'Item'
        obj.get_votes_total.return_value = 8
        obj.get_votes_score.return_value = 3.6
        table.table.return_value.gdo_max_vote_score.return_value = 4
        with (patch.object(Application, 'storage', return_value={'HTTP_ACCEPT': 'application/json'}),
              patch.object(Application, 'EVENTS', MagicMock(publish=AsyncMock()), create=True),
              patch('gdo.vote.MethodVote.t', return_value='Vote saved'),
              patch('gdo.vote.MethodVote.GDT_CSRF.generate_token', return_value='new-token')):
            result = await self.method.gdo_execute()
        self.assertEqual('200 OK', result.status)
        self.assertEqual({'ok': True, 'message': 'Vote saved', 'votes': 8, 'score': 3.6,
                          'maximum': 4, 'csrf': 'new-token'}, json.loads(result.body))
        obj.recalculate_votes.assert_called_once()
        self.method.redirect_msg.assert_not_called()

    async def test_ajax_revote_updates_the_existing_vote_and_rotates_token(self):
        previous = MagicMock()
        previous.save_vals.return_value = previous
        obj, table = self.fake_vote(previous)
        obj.get_votes_total.return_value = 1
        obj.get_votes_score.return_value = 3.0
        table.table.return_value.gdo_max_vote_score.return_value = 4
        publish = AsyncMock()
        with (patch.object(Application, 'storage', return_value={'HTTP_ACCEPT': 'application/json'}),
              patch.object(Application, 'EVENTS', MagicMock(publish=publish), create=True),
              patch('gdo.vote.MethodVote.Time.get_date', return_value='2026-12-08 12:00:00.000'),
              patch('gdo.vote.MethodVote.t', return_value='Vote saved'),
              patch('gdo.vote.MethodVote.GDT_CSRF.generate_token', return_value='next')):
            result = await self.method.gdo_execute()
        self.assertEqual('200 OK', result.status)
        self.assertEqual({'ok': True, 'message': 'Vote saved', 'votes': 1, 'score': 3.0,
                          'maximum': 4, 'csrf': 'next'}, json.loads(result.body))
        previous.save_vals.assert_called_once_with({
            'vote_score': '3', 'vote_reason': None, 'vote_created': '2026-12-08 12:00:00.000',
        })
        table.blank.assert_not_called()
        obj.recalculate_votes.assert_called_once_with()
        publish.assert_awaited_once_with('vote_casted', obj, previous)

    async def test_ajax_denied_revote_rotates_token_but_invalid_csrf_does_not(self):
        previous = MagicMock()
        _, table = self.fake_vote(previous)
        self.method.gdo_can_revote = MagicMock(return_value=False)
        with (patch.object(Application, 'storage', return_value={'HTTP_ACCEPT': 'application/json'}),
              patch('gdo.vote.MethodVote.t', side_effect=lambda key: key),
              patch('gdo.vote.MethodVote.GDT_CSRF.generate_token', return_value='next') as mint):
            duplicate = await self.method.gdo_execute()
            self.csrf.return_value = False
            forbidden = await self.method.gdo_execute()
        self.assertEqual('409 Conflict', duplicate.status)
        self.assertEqual({'ok': False, 'message': 'err_already_liked', 'csrf': 'next'}, json.loads(duplicate.body))
        self.assertEqual('403 Forbidden', forbidden.status)
        self.assertEqual({'ok': False, 'message': 'err_csrf'}, json.loads(forbidden.body))
        mint.assert_called_once()
        self.method.gdo_can_revote.assert_called_once_with(self.method._env_user)
        previous.save_vals.assert_not_called()
        table.blank.assert_not_called()

    async def test_recurring_vote_waits_for_cooldown_then_inserts_a_new_row(self):
        previous = MagicMock()
        obj, table = self.fake_vote(previous)
        table.gdo_vote_cooldown.return_value = 60
        self.method.gdo_web_vote_return = MagicMock(return_value=None)
        now = 159.999
        with (patch('gdo.vote.MethodVote.Time.get_time', side_effect=lambda *args: 100 if args else now),
              patch.object(Application, 'EVENTS', MagicMock(publish=AsyncMock()), create=True)):
            self.assertIs(await self.method.gdo_execute(), self.method.err.return_value)
            table.blank.assert_not_called()
            now = 160
            await self.method.gdo_execute()
        table.blank.assert_called_once_with({'vote_item': '7', 'vote_score': '3', 'vote_reason': None})
        previous.save_vals.assert_not_called()
        obj.recalculate_votes.assert_called_once_with()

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
