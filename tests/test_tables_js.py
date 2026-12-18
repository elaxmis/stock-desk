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
        td=os.path.join(os.path.dirname(f),'tabs')
        all_html=p+(''.join(open(os.path.join(td,fn)).read() for fn in os.listdir(td)) if os.path.isdir(td) else '')
        assert '<table class=dt' in p and 'parseSortValue' in p and 'showing ' in p
        assert "data-min-label='min avg volume" in all_html and "data-min-label='min upside %'" in all_html and "data-min-label='min score'" in all_html
