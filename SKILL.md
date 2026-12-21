---
name: nl-vpn-multiserver
description: >
  Проектирование, развёртывание, аудит и поддержка мультисерверной VPN-инфраструктуры
  на 3x-ui/Xray (мастер + ноды): единая Happ-подписка и RU/не-RU split, self-steal
  REALITY SNI, Hysteria2, AmneziaWG 3.1, Server-side failover, Telegram-бот 3x-ui
  (патчи и доработки), долгосрочные сертификаты Let's Encrypt/ACME, hardening Ubuntu,
  диагностика DPI/SNI, ноды через SSH-туннели. Использовать при задачах: 3x-ui,
  Xray, REALITY/self-steal, Happ, Hysteria2, AmneziaWG, ноды 3x-ui, Telegram-бот
  3x-ui, ACME/сертификаты, RU DPI/SNI, аудит и обслуживание VPN-серверов.
---

# NL VPN Multiserver

Практический скилл для мультисерверного VPN на 3x-ui/Xray: мастер и несколько нод,
Happ-подписка, self-steal REALITY, Hysteria2, AmneziaWG и Telegram-бот.

## Инварианты (не нарушать)

- Панели 3x-ui слушают только `127.0.0.1`; доступ - SSH-туннель. Наружу открыты только
  `22/tcp`, `443/tcp`, `8443/tcp`, `8443/udp`, `51820/udp` и порт HTTPS-подписки.
- Один общий клиент (UUID, SubID, Hysteria auth, AWG client keys) на все серверы/протоколы;
  у каждого сервера уникальны REALITY-ключи, shortId, XHTTP path, Salamander-пароль,
  AWG server keys и HeaderProtectionKey.
- REALITY только **self-steal**: собственный домен, валидный сертификат и локальный
  nginx target `127.0.0.1:8444` (`ssl_reject_handshake on`). Сторонние SNI
  (`www.microsoft.com`, `www.apple.com`, CDN) запрещены провайдером/ТСПУ.
- Домен self-steal должен проходить DPI из РФ: `*.sslip.io`, `*.nip.io`,
  `*.duckdns.org` и ряд DDNS режутся по SNI; `traefik.me` проходит, но у LE лимит
  50 сертификатов/неделю на зону; `backname.io` - рабочий вариант
  (`<IP-через-дефис>.backname.io`).
- Сертификаты только долгосрочные (LE 90 дней, ECDSA P-256/ec-384) и с автопродлением;
  6-дневные IP-сертификаты `shortlived` не использовать для подписки/Hysteria2.
- Один сертификат на сервер используется для nginx-подписки, self-steal target и Hysteria2.
  Reload-хук ACME: `nginx -s reload` и `systemctl reload x-ui` (USR1 перезапускает
  только Xray, не панель).
- Подписка: 3x-ui sub-server на `127.0.0.1:2096`, снаружи nginx HTTPS с
  `ssl_reject_handshake` для чужих SNI. Заголовки Happ:
  `subscriptions-sort-type: ping`, `autoswitch-on-wifi: switch_push`,
  `autoswitch-on-wifi-timeout: 2`.
- Клиент `main@...` привязан ко всем inbound'ам всех серверов; подписка мастера содержит
  все ссылки, у каждой ноды есть своя резервная подписка.
- В 3x-ui `subDomain` проверяется middleware по `Host`: после смены домена нужен
  SIGHUP/restart sub-server, `systemctl reload x-ui` (USR1) недостаточно.
- Ноды подключаются к мастеру через отдельный SSH-туннель на `127.0.0.1` с отдельным
  ключом, ограниченным `permitopen="127.0.0.1:<panel_port>"`; API-токен ноды - scope
  `node-sync`.
- Telegram-бот включён **только на мастере** (на нодах выключен, иначе `409 Conflict`).
  Один админ-чат, без отдельного чата алертов. Пункты «Состояние сервера» и `/nodes`
  показывают единую сводку по всем серверам; при создании клиента бот присылает только
  основную подписку, остальные ссылки/QR - по кнопкам.
- Не создавать дополнительных sudo-пользователей без просьбы; вход по SSH-ключу.
- В публичных файлах/репозиториях только плейсхолдеры `<SERVER_IP>`, `<DOMAIN>`,
  `<UUID>`, `<SUB_ID>`, `<API_TOKEN>`; реальные секреты не коммитить.

## Сценарии и порядок работы

1. **Аудит существующего сервера/инфраструктуры**: сначала read-only,
   `references/hardening-ops.md`, `scripts/audit.sh`. Проверить сервисы, failed units,
   apt/reboot, UFW, порты, сертификаты/ACME, логи Xray/nginx, ноды, подписки.
2. **Новый сервер как нода**: `references/3x-ui-nodes.md` и `references/self-steal-tls.md`,
   копия бинарника/структуры панели, свой panel port/path/GUID/TOTP/токены, уникальные
   ключи inbound'ов, сертификат, UFW, SSH-туннель с мастера, `nodes/add`, adoption,
   shareAddr, привязка клиента, резервная подписка.
3. **Подписка/подключения/Happ**: `references/architecture.md`,
   `references/xray-failover.md`.
4. **REALITY/сертификаты/DPI**: `references/self-steal-tls.md`,
   `references/troubleshooting.md`.
5. **Telegram-бот 3x-ui**: `references/telegram-bot.md`, список патчей, сборка и деплой.
6. **Инцидент**: `references/troubleshooting.md` (симптом, причина, исправление).
7. **Падение/перенос мастера**: `references/master-failover.md`, сначала убедиться, что ноды
   работают, затем восстановить БД из шифрованного бэкапа на relay или поднять новый мастер
   и переключить на него relay-туннель.

## Карта справочников

| Файл | Содержание |
|---|---|
| `references/architecture.md` | Архитектура мастера и нод, порты, протоколы, подписки, Happ, RU split, failover |
| `references/self-steal-tls.md` | Self-steal SNI, выбор домена, backname/ACME, nginx-конфиги, сертификаты, частые ошибки |
| `references/3x-ui-nodes.md` | 3x-ui: панель, ноды, SSH-туннели, node-sync, 403-фикс, добавление ноды, AWG-нюанс |
| `references/xray-failover.md` | Xray inbound/outbound/balancer/observatory, Happ routing, линки, тесты |
| `references/telegram-bot.md` | Все доработки бота, health-монитор, сборка, логи, ограничения |
| `references/android-control.md` | Control API в x-ui, pairing/токены и scope, relay-gateway, локальный агент ноды / Split Control Plane, provisioning нового сервера с автооткатом, Android-приложение v2.5 (in-app алерты, инструкция, подбор SNI, обновление APK через relay, смена IP, переименование серверов, SSH-ключ) и сборка APK |
| `references/master-failover.md` | Ручное восстановление и переключение мастера из шифрованного бэкапа на relay, офлайн-расшифровка `.nlvpnbk`, ограничения без своего домена |
| `references/android-changelog.md` | История версий Android/Control API v19-v28 (открывать только при разборе изменений) |
| `references/hardening-ops.md` | Hardening Ubuntu, UFW/fail2ban/sysctl/BBR/apt, чек-лист аудита, что норма в логах |
| `references/troubleshooting.md` | Диагностика типовых поломок |
| `templates/` | Шаблоны nginx, systemd, health-конфига, hardening drop-in |
| `scripts/` | `xui_api.py`, `audit.sh`, `check_no_secrets.sh`, `nlvpnbk-decrypt.py` |

## Быстрые проверки

```bash
# сервисы и порты
systemctl is-active x-ui nginx fail2ban ssh
ss -lntup | grep -E ':(22|443|8443|2096|8444|<SUB_PORT>|<PANEL_PORT>)\b'
ufw status verbose

# сертификаты и ACME
/root/.acme.sh/acme.sh --list
openssl x509 -in /root/cert/selfsteal/fullchain.pem -noout -subject -dates
crontab -l | grep acme

# 3x-ui / ноды / подписка
python3 scripts/xui_api.py --env <env-file> --local-port <tunnel-port> get server/status
curl -sS -D - -o /dev/null -A 'Happ/1.0' 'https://<DOMAIN>:<SUB_PORT>/<SUB_PATH>/<SUB_ID>'
```

Подробности и готовые команды есть в references и шаблонах.
