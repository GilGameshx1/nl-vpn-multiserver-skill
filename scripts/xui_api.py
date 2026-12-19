#!/usr/bin/env python3
"""Мини-клиент HTTP API 3x-ui (stdlib) через локальный SSH-туннель.

Пример:
  python3 xui_api.py --env creds/serv1.env --local-port 13947 get server/status
  python3 xui_api.py --env creds/serv1.env --local-port 13947 get inbounds/list
  python3 xui_api.py --env creds/serv1.env --local-port 13947 post setting/testTgBot
  python3 xui_api.py --env creds/serv1.env --local-port 13947 post_json nodes/add '{"name":"..."}'

Env-файл (chmod 600, не коммитить):
  PANEL_PATH=<base-path без крайних слешей>
  API_TOKEN=<admin API token>
"""
import argparse
import json
import sys
import urllib.parse
import urllib.request


def load_env(path):
    out = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            k, v = line.split('=', 1)
            out[k] = v.strip().strip("'\"")
    return out


class XuiApi:
    def __init__(self, base_url, token, timeout=60):
        self.base_url = base_url.rstrip('/')
        self.token = token
        self.timeout = timeout

    @classmethod
    def from_env(cls, env_path, local_port):
        env = load_env(env_path)
        base = f"http://127.0.0.1:{local_port}/{env['PANEL_PATH'].strip('/')}/panel/api"
        return cls(base, env['API_TOKEN']), env

    def _request(self, method, path, data=None, json_body=None, content_type=None):
        url = f"{self.base_url}/{path.lstrip('/')}"
        headers = {'Authorization': f'Bearer {self.token}'}
        body = None
        if json_body is not None:
            body = json.dumps(json_body).encode()
            headers['Content-Type'] = 'application/json'
        elif data is not None:
            if isinstance(data, (bytes, bytearray)):
                body = bytes(data)
            else:
                body = urllib.parse.urlencode(data, doseq=True).encode()
            headers['Content-Type'] = content_type or 'application/x-www-form-urlencoded'
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read()
            ctype = resp.headers.get('Content-Type', '')
            if 'json' in ctype or raw[:1] in (b'{', b'['):
                return json.loads(raw)
            return raw.decode('utf-8', 'replace')

    def get(self, path):
        return self._request('GET', path)

    def post(self, path, data=None, **kw):
        return self._request('POST', path, data=data if data is not None else {}, **kw)

    def post_json(self, path, obj):
        return self._request('POST', path, json_body=obj)

    def upload(self, path, fields, files):
        import os
        boundary = '----xui' + os.urandom(12).hex()
        chunks = []
        for k, v in fields.items():
            chunks.append(
                f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        for k, (fn, content, ctype) in files.items():
            chunks.append(
                f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{fn}"\r\n'
                f'Content-Type: {ctype}\r\n\r\n'.encode() + content + b'\r\n')
        chunks.append(f'--{boundary}--\r\n'.encode())
        return self._request('POST', path, data=b''.join(chunks),
                             content_type=f'multipart/form-data; boundary={boundary}')


def main():
    ap = argparse.ArgumentParser(description='3x-ui API client (SSH tunnel required)')
    ap.add_argument('--env', required=True)
    ap.add_argument('--local-port', type=int, required=True)
    ap.add_argument('action', choices=['get', 'post', 'post_json'])
    ap.add_argument('path')
    ap.add_argument('payload', nargs='?')
    args = ap.parse_args()
    api, _ = XuiApi.from_env(args.env, args.local_port)
    if args.action == 'get':
        res = api.get(args.path)
    elif args.action == 'post':
        data = json.loads(args.payload) if args.payload else {}
        res = api.post(args.path, data)
    else:
        res = api.post_json(args.path, json.loads(args.payload) if args.payload else {})
    json.dump(res, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write('\n')


if __name__ == '__main__':
    main()
