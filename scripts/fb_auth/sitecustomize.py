"""Login dos robôs no banco do Hub (segurança, etapa 3) — carregado sozinho pelo Python
quando o workflow põe PYTHONPATH=scripts/fb_auth.

No GitHub Actions (com `permissions: id-token: write`), pede ao GitHub um token OIDC
assinado, troca pela função roboToken (que confere repositório e ramo main) e põe
`auth=<idToken>` em toda chamada urllib ao banco principal. Fora do Actions, ou se algo
falhar, segue sem login (como antes) e avisa no log. O token é mascarado no log.
"""
import json
import os
import sys
import threading
import time
import urllib.parse
import urllib.request

_DB = 'https://justburger-producao-e9b27-default-rtdb.firebaseio.com'
_FUNCAO = 'https://us-central1-justburger-producao-e9b27.cloudfunctions.net/roboToken'
_AUD = 'justburger-producao-e9b27'
_original = urllib.request.urlopen
_cache = {'tok': '', 'vence': 0}
_trava = threading.Lock()


def _token():
    with _trava:
        if _cache['vence'] > time.time():
            return _cache['tok']
        url = os.environ.get('ACTIONS_ID_TOKEN_REQUEST_URL')
        bearer = os.environ.get('ACTIONS_ID_TOKEN_REQUEST_TOKEN')
        if not url or not bearer:
            _cache.update(tok='', vence=time.time() + 3600)
            return ''
        try:
            req = urllib.request.Request(url + ('&' if '?' in url else '?') + 'audience=' + _AUD,
                                         headers={'Authorization': 'Bearer ' + bearer})
            with _original(req, timeout=30) as r:
                oidc = json.load(r)['value']
            req = urllib.request.Request(_FUNCAO, data=b'{}', method='POST',
                                         headers={'Authorization': 'Bearer ' + oidc, 'Content-Type': 'application/json'})
            with _original(req, timeout=30) as r:
                j = json.load(r)
            print('::add-mask::' + j['idToken'], flush=True)
            _cache.update(tok=j['idToken'], vence=time.time() + int(j.get('expiresIn', 3600)) - 300)
            print('[fb_auth] login do robô no banco: ok', file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            print('[fb_auth] sem login no banco (seguindo sem):', e, file=sys.stderr)
            _cache.update(tok='', vence=time.time() + 300)
        return _cache['tok']


def _urlopen(url, *args, **kwargs):
    u = url.full_url if isinstance(url, urllib.request.Request) else url
    if isinstance(u, str) and u.startswith(_DB) and 'auth=' not in u:
        t = _token()
        if t:
            novo = u + ('&' if '?' in u else '?') + 'auth=' + urllib.parse.quote(t, safe='')
            if isinstance(url, urllib.request.Request):
                url.full_url = novo
            else:
                url = novo
    return _original(url, *args, **kwargs)


urllib.request.urlopen = _urlopen
