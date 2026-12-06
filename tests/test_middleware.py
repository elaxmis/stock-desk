import os, shutil, subprocess, pytest
@pytest.mark.skipif(shutil.which('node') is None, reason='node not installed')
def test_basic_auth_utf8_passwords():
    r=subprocess.run(['node',os.path.join(os.path.dirname(__file__),'middleware_test.mjs')],capture_output=True,text=True,timeout=60)
    assert r.returncode==0, r.stdout+r.stderr
