import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Event
from unittest.mock import patch

import mysql.connector

from gdo.vote.GDO_VoteTable import GDO_VoteTable
from gdo.vote.MethodVote import MethodVote
from gdo.quote.GDO_QuoteVote import GDO_QuoteVote
from gdo.quote.test.test_quote import QuoteTestCase
from gdotest.TestUtil import cli_gizmore, cli_plug
from gdo.base.Application import Application


class VoteModesTest(unittest.TestCase):
    def test_defaults_are_editable_single_vote_and_all_time(self):
        self.assertEqual(0, GDO_VoteTable.gdo_vote_cooldown(None))
        self.assertEqual(0, GDO_VoteTable.gdo_vote_window(None))
        self.assertTrue(MethodVote.gdo_can_revote(None, None))


class RecurrentVoteTest(QuoteTestCase):
    async def test_row_lock_sees_vote_committed_after_snapshot(self):
        user = cli_gizmore()
        cli_plug(user, '$qtadd Concurrent vote')
        from gdo.quote.GDO_Quote import GDO_Quote
        quote_table = GDO_Quote.table().gdo_table_name()
        vote_table = GDO_QuoteVote.table().gdo_table_name()
        db = Application.db()
        inserted = Event()
        snapshot_taken = Event()

        def connection():
            return mysql.connector.connect(host=db.db_host, user=db.username,
                                           password=db.password, database=db.db_name)

        def first():
            with closing(connection()) as conn:
                cur = conn.cursor()
                conn.start_transaction(isolation_level='REPEATABLE READ')
                cur.execute(f'SELECT quote_id FROM {quote_table} WHERE quote_id=1 FOR UPDATE')
                cur.fetchall()
                cur.execute(f'INSERT INTO {vote_table} (vote_item, vote_creator, vote_score, vote_created) '
                            'VALUES (1, %s, 3, NOW(3))', (user.get_id(),))
                inserted.set()
                if not snapshot_taken.wait(5):
                    raise AssertionError('second transaction did not take its snapshot')
                conn.commit()

        def second():
            with closing(connection()) as conn:
                cur = conn.cursor()
                conn.start_transaction(isolation_level='REPEATABLE READ')
                if not inserted.wait(5):
                    raise AssertionError('first transaction did not insert')
                cur.execute(f'SELECT COUNT(*) FROM {vote_table} WHERE vote_item=1')
                self.assertEqual(0, cur.fetchone()[0])
                snapshot_taken.set()
                cur.execute(f'SELECT quote_id FROM {quote_table} WHERE quote_id=1 FOR UPDATE')
                cur.fetchall()
                cur.execute(f'SELECT vote_id FROM {vote_table} WHERE vote_item=1 '
                            'AND vote_creator=%s ORDER BY vote_created DESC, vote_id DESC LIMIT 1 FOR UPDATE',
                            (user.get_id(),))
                self.assertIsNotNone(cur.fetchone())
                cur.execute(f'SELECT COUNT(*) FROM {vote_table} WHERE vote_item=1 FOR UPDATE')
                self.assertEqual(1, cur.fetchone()[0])
                conn.rollback()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first_result = pool.submit(first)
            second_result = pool.submit(second)
            first_result.result(timeout=10)
            second_result.result(timeout=10)

    async def test_defaults_replace_the_score_without_adding_a_vote(self):
        user = cli_gizmore()
        cli_plug(user, '$qtadd A one-time vote')
        self.assertIn('registered', cli_plug(user, '$qtup --score=3 1'))
        Application.TIME += 86400
        self.assertIn('registered', cli_plug(user, '$qtup --score=4 1'))
        from gdo.quote.GDO_Quote import GDO_Quote
        quote = GDO_Quote.table().get_by_id('1')
        self.assertEqual(1, quote.get_votes_total())
        self.assertEqual(4, quote.get_votes_score())

    async def test_rolling_without_recurrent_counts_an_updated_vote_again(self):
        user = cli_gizmore()
        with patch.object(GDO_QuoteVote, 'gdo_vote_window', return_value=60):
            cli_plug(user, '$qtadd A rolling vote')
            self.assertIn('registered', cli_plug(user, '$qtup --score=3 1'))
            Application.TIME += 61
            from gdo.quote.GDO_Quote import GDO_Quote
            quote = GDO_Quote.table().get_by_id('1')
            self.assertEqual(0, quote.get_votes_total())
            self.assertIn('registered', cli_plug(user, '$qtup --score=4 1'))
            quote = GDO_Quote.table().get_by_id('1')
            self.assertEqual(1, quote.get_votes_total())
            self.assertEqual(4, quote.get_votes_score())

    async def test_recurrent_without_rolling_counts_all_votes(self):
        user = cli_gizmore()
        with patch.object(GDO_QuoteVote, 'gdo_vote_cooldown', return_value=60):
            cli_plug(user, '$qtadd An all-time recurring vote')
            self.assertIn('registered', cli_plug(user, '$qtup --score=2 1'))
            Application.TIME += 60
            self.assertIn('registered', cli_plug(user, '$qtup --score=4 1'))
            Application.TIME += 86400
            from gdo.quote.GDO_Quote import GDO_Quote
            quote = GDO_Quote.table().get_by_id('1')
            self.assertEqual(2, quote.get_votes_total())
            self.assertEqual(3, quote.get_votes_score())

    async def test_cooldown_and_rolling_window(self):
        user = cli_gizmore()
        with patch.object(GDO_QuoteVote, 'gdo_vote_cooldown', return_value=60), \
             patch.object(GDO_QuoteVote, 'gdo_vote_window', return_value=120):
            cli_plug(user, '$qtadd A recurring vote')
            self.assertIn('registered', cli_plug(user, '$qtup --score=3 1'))
            self.assertNotIn('registered', cli_plug(user, '$qtup --score=4 1'))
            Application.TIME += 60
            self.assertIn('registered', cli_plug(user, '$qtup --score=4 1'))
            from gdo.quote.GDO_Quote import GDO_Quote
            quote = GDO_Quote.table().get_by_id('1')
            self.assertEqual(2, quote.get_votes_total())
            self.assertEqual(3.5, quote.get_votes_score())
            ranking = (GDO_QuoteVote.table().active_votes(None, 'vote_item, COUNT(*) AS votes')
                       .group('vote_item').exec(False).fetch_row())
            self.assertEqual(2, int(ranking[1]))
            Application.TIME += 60
            self.assertEqual(2, quote.get_votes_total())
            Application.TIME += 1
            self.assertEqual(1, quote.get_votes_total())
            self.assertEqual(4, quote.get_votes_score())
            Application.TIME += 120
            self.assertEqual(0, quote.get_votes_total())
            self.assertEqual(0, quote.get_votes_score())
