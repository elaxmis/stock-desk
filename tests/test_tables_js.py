"""Sortable/filterable tables: the JS helpers (node) and their presence on both built pages."""
import os, subprocess
H=os.path.dirname(__file__)
def test_sort_parsing_and_filtering_js():
    r=subprocess.run(['node',os.path.join(H,'tables_test.mjs')],capture_output=True,text=True,timeout=60)
    assert r.returncode==0, r.stdout+r.stderr
def test_both_pages_have_sortable_tables_and_min_filters():
    d=os.path.join(H,'..','dashboard')
    if not os.path.exists(os.path.join(d,'guest','index.html')): return
    for f in (os.path.join(d,'index.html'),os.path.join(d,'guest','index.html')):
        p=open(f).read()
        assert '<table class=dt' in p and 'parseSortValue' in p and 'showing ' in p
        assert "data-min-label='min avg volume" in p and "data-min-label='min upside %'" in p and "data-min-label='min score'" in p
