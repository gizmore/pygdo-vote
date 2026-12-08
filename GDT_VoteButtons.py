from html import escape

from gdo.base.Application import Application
from gdo.base.GDT import GDT
from gdo.base.Trans import t
from gdo.form.GDT_CSRF import GDT_CSRF


class GDT_VoteButtons(GDT):
    """Render a POST score picker for any MethodVote-backed object."""

    def __init__(self, action, item):
        super().__init__()
        self._action = action
        self._item = item

    def render_html(self):
        user = Application.get_current_user()
        if not (Application.IS_HTTP and user and user.is_authenticated() and user.is_persisted()):
            return ''
        environ = Application.storage('environ', {})
        # All cards on the page share one one-use token, so a long result list
        # cannot evict its first cards' tokens from GDT_CSRF's bounded storage.
        if 'pygdo.vote.csrf' not in environ:
            environ['pygdo.vote.csrf'] = GDT_CSRF().generate_token()
        token = environ['pygdo.vote.csrf']
        if not token:
            return ''
        votes = self._item.gdo_votes_table()
        maximum = votes.gdo_max_vote_score()
        label = escape(t('vote_button_group'))
        buttons = ''.join(
            f'<button type="submit" class="btn btn-sm btn-outline-primary" name="score" value="{score}" '
            f'aria-label="{escape(t("vote_button_score", (score, maximum)))}">{score}</button>'
            for score in range(votes.gdo_min_vote_score(), maximum + 1)
        )
        return (f'<form method="post" class="gdt-vote-buttons" action="{escape(self._action)}">'
                f'<input type="hidden" name="id" value="{escape(str(self._item.get_id()))}">'
                f'<input type="hidden" name="csrf" value="{escape(token)}">'
                f'<div class="d-flex flex-wrap gap-1 align-items-center" role="group" aria-label="{label}">'
                f'<span>{label}</span>{buttons}</div></form>')
