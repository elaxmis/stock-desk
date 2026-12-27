"""Daily list of the Stock Funnel tab (stock_funnel_fetch.py): a bad list must never replace a good one."""
import json, os
import pytest
import stock_funnel_fetch as F, stock_funnel_view as V
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOOD = json.load(open(f'{ROOT}/results/stock_funnel.json'))
class Answer:
    def __init__(s, text, ok=True): s.text, s.ok = text, ok
    def raise_for_status(s):
        if not s.ok: raise OSError('404')
def run(root, d, ok=True): return F.main(str(root), lambda u: Answer(d if isinstance(d, str) else json.dumps(d), ok))

def test_a_newer_list_is_used_and_an_older_one_is_not(tmp_path):
    assert 'list of 2026-12-24' in run(tmp_path, GOOD) and V.load(str(tmp_path))['day'] == '2026-12-24'
    assert 'kept' in run(tmp_path, dict(GOOD, day='2026-12-23')) and V.load(str(tmp_path))['day'] == '2026-12-24'

@pytest.mark.parametrize('bad', ['', '{"day": ', '[]', dict(GOOD, day='2999-01-01'), dict(GOOD, extra=1), dict(GOOD, names=GOOD['names'][:5]), dict(GOOD, names=GOOD['names'][:30] * 2),
                                 dict(GOOD, names=[dict(GOOD['names'][0], t='<script>'), *GOOD['names'][1:]]), dict(GOOD, names=[dict(GOOD['names'][0], price='1'), *GOOD['names'][1:]])])
def test_a_broken_list_leaves_the_last_good_one(tmp_path, bad):
    run(tmp_path, GOOD); assert 'not updated' in run(tmp_path, bad) and V.load(str(tmp_path)) == GOOD

def test_no_answer_leaves_the_tab_as_it_was(tmp_path):
    assert 'not updated' in run(tmp_path, GOOD, ok=False) and V.load(str(tmp_path)) is None

def test_the_committed_list_is_used_when_nothing_was_fetched(): assert V.load(ROOT)['names']

def test_words_in_the_list_cannot_add_page_code():
    k = dict(GOOD['names'][0], name='<script>x</script>', sector='<b>', risk=['<i>']); assert '<script>x' not in V.funnel(dict(GOOD, names=[k, *GOOD['names'][1:]]))
