# 3x-ui: панель, ноды, туннели, патчи

## Панель

- Бинарник/каталог: `/usr/local/x-ui/` (владелец 1001:1001), systemd unit
  `/etc/systemd/system/x-ui.service`, БД `/etc/x-ui/x-ui.db` (не `/usr/local/x-ui/x-ui.db`).
- Права: `/etc/x-ui` 700, `x-ui.db`, `-wal`, `-shm` 600 root:root.
- Панель слушает `127.0.0.1:<PANEL_PORT>` с `<PANEL_PATH>`; 2FA TOTP включён; вход
  только через SSH-туннель.
- `x-ui.service` hardening drop-in: `LimitNOFILE=1048576`, `NoNewPrivileges=yes`,
  `PrivateTmp=yes`, `ProtectKernelTunables=yes`, `ProtectControlGroups=yes`,
  `RestrictSUIDSGID=yes`.
- Ключевые settings в БД: `webListen`, `webPort`, `webBasePath`, `subListen`,
  `subPort`, `subPath`, `subDomain`, `subURI`, `subJsonEnable`, `subEnableRouting`,
  `subRoutingRules`, `subTitle`, `subUpdates`, `twoFactorEnable`, `twoFactorToken`,
  `panelGuid`, `secret`, `xrayTemplateConfig`, `tgBot*`.
- `x-ui.db` WAL-режим: бэкап только `sqlite3 .backup`, не `cp`.

## Логи и типовые сообщения

- `/var/log/x-ui/3xui.log` (см. также `journalctl -u x-ui`), `/usr/local/x-ui/bin/config.json`
  — реально применённый Xray-конфиг.
- `ERROR - XRAY: ... accept tcp [::]:443: use of closed network connection` при
  `reload`/restart — нормально, transient.
- `remote ... activeInbounds: HTTP 403` каждые 5 сек — баг scope node-sync, см. ниже.
- `node traffic sync: fetch from <node> failed: context deadline exceeded` — единичные
  таймауты SSH-туннеля; статус/подписки работают; следить при учащении.
- `node heartbeat: transient probe failure ignored` — DEBUG-запись debounce: online-нода
  помечается offline только после 3 неудачных probe подряд (таймаут 6 с), поэтому
  одиночные задержки канала не дают ложных `node.down/up`.
- `observatory/burst: error ping ... nl-main: io: read/write on closed pipe` —
  периодический шум probe HEAD; на выбор outbound не влияет.

## Фикс 403 `activeInbounds` (node-sync)

В исходниках панели `internal/web/controller/api.go` в `nodeSyncScopeAllow` нет
маршрута `/clients/activeInbounds`; джоба `node_traffic_sync_job.go` дергает его каждые
5 секунд, ловит 403 и спамит лог. Исправление:

```go
// internal/web/controller/api.go => nodeSyncScopeAllow
"/clients/activeInbounds": {http.MethodPost: {}},
```

Обновить ожидаемый список в `internal/web/controller/api_auth_test.go`, прогнать
`go test ./internal/web/controller/ ./internal/web/service/tgbot/`, пересобрать
бинарник и выкатить (на ноду тоже — именно она отдаёт 403 мастеру).

## Ноды и SSH-туннели

- Мастер: каждый node-туннель — отдельный systemd unit (`node-tunnel-<name>.service`),
  `ssh -NT -o BatchMode=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=20
  -o ServerAliveCountMax=3 -o StrictHostKeyChecking=accept-new
  -o UserKnownHostsFile=/root/.ssh/known_hosts_<name>
  -i /root/.ssh/<name>_tunnel_ed25519
  -L 127.0.0.1:<LOCAL_TUNNEL_PORT>:127.0.0.1:<NODE_PANEL_PORT> root@<NODE_IP>`
- На ноде в `/root/.ssh/authorized_keys` ключ туннеля ограничивать:
  `restrict,port-forwarding,permitopen="127.0.0.1:<NODE_PANEL_PORT>" <pubkey>`.
- Node в мастере добавлять через API `POST nodes/add` (JSON или form):
  ```json
  {
    "name": "<NODE_NAME>",
    "remark": "<описание>",
    "scheme": "http",
    "address": "127.0.0.1",
    "port": <LOCAL_TUNNEL_PORT>,
    "basePath": "/<NODE_PANEL_PATH>/",
    "apiToken": "<NODE_API_TOKEN>",
    "enable": true,
    "allowPrivateAddress": true,
    "tlsVerifyMode": "skip",
    "inboundSyncMode": "all"
  }
  ```
  `apiToken` — токен scope `node-sync` ноды (создаётся в `api_tokens`); мастер шифрует
  его в БД (`NODE_TOKEN_ENCRYPTION` ключ должен быть настроен).
- `nodes/add` сам пробует probe (`/server/status` через туннель). После добавления
  node-sync job импортирует inbound'ы ноды (`node_id = <id>`) и создаёт
  `client_inbounds` для клиентов, присутствующих в inbound-настройках ноды.
- На мастере у импортированных inbound'ов ноды проверить/выставить
  `share_addr_strategy='custom'` и `share_addr='<NODE_IP>'`: иначе ссылки получат
  `127.0.0.1`. Обычно обновляется через `POST panel/api/inbounds/update/<id>` (JSON),
  но **AmneziaWG**: `inbounds/update` возвращает `amneziawg inbounds cannot be assigned
  to a node` (протокол не в `nodeEligibleProtocols`). Для AWG-строки ноды менять
  `share_addr_strategy/share_addr` напрямую в SQLite мастера (короткая транзакция,
  затем проверить ссылки):
  ```sql
  UPDATE inbounds SET share_addr_strategy='custom', share_addr='<NODE_IP>'
  WHERE id=<AWG_INBOUND_ID> AND node_id=<NODE_ID>;
  ```
- Удаление/ремонт ноды: смотреть `nodes`, `inbounds WHERE node_id=...`,
  `client_inbounds`, `node_client_*`; перед правками — бэкап БД.

## Как добавить новую ноду «один-в-один»

1. Базовая ОС: apt update/upgrade/dist-upgrade, reboot в новое ядро, 0 pending.
2. Установить/скопировать 3x-ui ту же версию (`/usr/local/x-ui`, `x-ui.service`,
   systemd drop-in, `/etc/x-ui/x-ui.db`). Для клона БД взять шаблон рабочей ноды и
   заменить уникальное:
   - `webPort`, `webBasePath`, `subPath`, `subJsonPath`, `subDomain`, `subURI`;
   - `panelGuid`, `secret`, `twoFactorToken` (TOTP), `users` (логин/пароль bcrypt),
     `api_tokens` (admin `install` + node-sync токен; хранить только SHA-256);
   - inbound'ы: tag/remark, `share_addr_strategy='custom'`, `share_addr=<NODE_IP>`,
     новые REALITY keypair/shortId/xhttp path, новый Hysteria salamander password,
     новые AWG server private/public/headerProtectionKey; сертификаты
     `/root/cert/selfsteal/...`, домен в `serverNames`/`xhttp.host`/
     `realitySettings.settings.serverName`/Hysteria TLS serverName;
   - очистить `client_traffics`, `client_global_traffics`, `inbound_client_ips`,
     `node_client_*`, `outbound_traffics`, `history_of_seeders`; сбросить sequence;
   - оставить общий клиент (email/uuid/subId/auth/wg client keys) и
     `client_inbounds` (id 1..4, для Vision `flow_override='xtls-rprx-vision'`).
3. Nginx selfsteal 8444 + подписка `<SUB_PORT>`, сертификат на новый домен (см.
   `self-steal-tls.md`), UFW, SSH hardening, fail2ban, sysctl, journald, unattended,
   уникальные hostname/machine-id.
4. Запустить x-ui, проверить `bin/config.json`, порты, AWG embedded interface.
5. С мастера поднять SSH-туннель/unit, добавить `nodes/add`, проверить adoption,
   shareAddr (включая SQLite-фикс AWG), подписку мастера.
6. Проверить с клиентского хоста XHTTP/Vision/Hysteria/AWG endpoints; для REALITY
   сделать реальный Xray-клиент тест через socks, а не только `curl` к подписке.

## Сборка пропатченной 3x-ui

- Источник: репозиторий `kolxz2/3x-ui` нужной версии (в работе — v3.7.0.2), Go
  `1.27.5`; если менялся фронтенд — Node 24 `npm build` в `internal/web/dist`.
- Патченные файлы бота: `internal/web/service/tgbot/*` (+ новые `tgbot_nodes.go`,
  `tgbot_extras.go`, `tgbot_master.go`, `tgbot_scheduler.go`, `tgbot_fail2ban.go`,
  `tgbot_client_tools.go`, `tgbot_improvements_test.go`, `tgbot_features_test.go`),
  `internal/web/job/node_heartbeat_job.go` + `node_heartbeat_debounce_test.go`,
  `internal/web/controller/api.go` + `api_auth_test.go`,
  `internal/web/translation/*.json`.
- Конфиг бота на мастере: `/etc/x-ui/bot-settings.json` (тихие часы/дайджест/
  закреплённый дашборд/таймзона, chmod 600) и state `/etc/x-ui/bot-state.json`
  (ID закреплённого дашборда, дата дайджеста, 600).
- Control API: `/etc/x-ui/control-api.json` (master/node + relay_url),
  `/etc/x-ui/control-devices.json`, `/etc/x-ui/control-pairing.json` (600);
  nginx location скрытого пути → `127.0.0.1:21600`; в master→node SSH-туннелях
  `-R 127.0.0.1:21601:127.0.0.1:21600` для relay через ноду. Детали —
  `android-control.md`.
- Сборка статического бинарника:
  ```bash
  CGO_ENABLED=1 GOOS=linux GOARCH=amd64 go build \
    -ldflags "-s -w -extldflags '-static'" -o /tmp/x-ui-patched .
  ```
- Деплой на сервер (с gzip, иначе scp 69 МБ может подвиснуть):
  ```bash
  cp -p /usr/local/x-ui/x-ui /root/x-ui-backup-<version/timestamp>
  install -m 755 -o 1001 -g 1001 /tmp/x-ui-patched /usr/local/x-ui/x-ui
  systemctl restart x-ui && sleep 4 && systemctl is-active x-ui
  ```
  При ошибке — вернуть backup и перезапустить. После деплоя проверить лог бота,
  отсутствие `Failed to localize`/panic, подписку HTTP 200.

## Полезные API-вызовы (через `xui_api.py` + SSH-туннель)

```text
GET  server/status
POST setting/all | setting/update
GET  inbounds/list | inbounds/get/<id>
POST inbounds/update/<id>           (JSON/form; AmneziaWG node caveat)
POST xray/ | xray/update             (шаблон Xray: outbounds, routing, observatory)
POST xray/balancerStatus | xray/balancerOverride (tag, target)
GET  clients/links/<email>
GET  nodes/list | POST nodes/add | nodes/update/<id>
POST setting/testTgBot
```
