import os,subprocess
def test_refresh_api_owner_only_and_guarded():
    r=subprocess.run(['node',os.path.join(os.path.dirname(__file__),'refresh_test.mjs')],capture_output=True,text=True,timeout=60)
    assert r.returncode==0, r.stdout+r.stderr
def test_refresh_button_owner_page_only():
    d=os.path.join(os.path.dirname(__file__),'..','dashboard')
    if not os.path.exists(os.path.join(d,'index.html')): return
    assert 'id=rf ' in open(os.path.join(d,'index.html')).read()
    assert 'id=rf ' not in open(os.path.join(d,'guest','index.html')).read()
