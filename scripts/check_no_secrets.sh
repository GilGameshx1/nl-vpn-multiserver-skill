#!/usr/bin/env bash
# Проверка репозитория скилла на случайные секреты. Запуск: bash scripts/check_no_secrets.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export ROOT
python3 - <<'PY'
import ipaddress
import os
import re
import sys

root = os.environ['ROOT']
bad = []
allow_ip = {'127.0.0.1', '0.0.0.0'}
for dirpath, dirnames, filenames in os.walk(root):
    dirnames[:] = [d for d in dirnames if d != '.git']
    for fn in filenames:
        path = os.path.join(dirpath, fn)
        rel = os.path.relpath(path, root)
        try:
            text = open(path, encoding='utf-8').read()
        except (UnicodeDecodeError, OSError):
            continue
        for m in re.finditer(r'\b(?:\d{1,3}\.){3}\d{1,3}\b', text):
            ip_s = m.group(0)
            try:
                ip = ipaddress.ip_address(ip_s)
            except ValueError:
                continue
            if ip_s in allow_ip or ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast:
                continue
            # TEST-NET / documentation ranges допустимы
            if any(ip in ipaddress.ip_network(net) for net in ('192.0.2.0/24', '198.51.100.0/24', '203.0.113.0/24')):
                continue
            bad.append((rel, 'public IPv4: ' + ip_s))
        if re.search(r'(?:vless|hysteria2|hy2|vmess|trojan|ss|vpn)://[^\s<]', text):
            bad.append((rel, 'готовая ссылка подключения'))
        if re.search(r'BEGIN [A-Z ]*PRIVATE KEY', text):
            bad.append((rel, 'приватный ключ'))
        if re.search(r'(?i)\b(?:password|secret|api[_-]?token|bot[_-]?token)\s*[=:]\s*["\']?[A-Za-z0-9_\-]{8,}', text):
            bad.append((rel, 'похоже на пароль/токен'))
        if re.search(r'\b\d{8,12}:[A-Za-z0-9_-]{30,}\b', text):
            bad.append((rel, 'Telegram bot token'))

if bad:
    for rel, what in bad:
        print(f'FAIL {rel}: {what}')
    sys.exit(1)
print('OK: секреты/реальные IP/ссылки не найдены')
PY
