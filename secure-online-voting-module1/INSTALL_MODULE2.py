"""Run once from the project directory that contains manage.py.
It safely patches the existing settings and root URLs, without replacing Module 1 files.
"""
from pathlib import Path
root = Path.cwd()
assert (root / 'manage.py').exists(), 'Run in directory containing manage.py'
assert (root / 'elections' / 'apps.py').exists(), 'Copy elections/ first'
settings = root / 'config' / 'settings.py'
urls = root / 'config' / 'urls.py'
s = settings.read_text(encoding='utf8')
if '"elections"' not in s and "'elections'" not in s:
    if 'INSTALLED_APPS = [' not in s:
        raise RuntimeError('Could not locate INSTALLED_APPS; add elections manually')
    s = s.replace('INSTALLED_APPS = [', 'INSTALLED_APPS = [\n    "elections",', 1)
    settings.write_text(s, encoding='utf8')
    print('Added elections to INSTALLED_APPS')
u = urls.read_text(encoding='utf8')
if 'include("elections.urls")' not in u and "include('elections.urls')" not in u:
    if 'urlpatterns = [' not in u:
        raise RuntimeError('Could not locate urlpatterns; add path manually')
    if 'from django.urls import include, path' not in u and 'from django.urls import path, include' not in u:
        raise RuntimeError('Root urls.py must import path and include before patching')
    u = u.replace('urlpatterns = [', 'urlpatterns = [\n    path("elections/", include("elections.urls")),', 1)
    urls.write_text(u, encoding='utf8')
    print('Added /elections/ URL')
print('Integration patch complete')
