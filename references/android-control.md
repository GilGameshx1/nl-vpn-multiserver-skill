# Control API и Android-приложение

## Архитектура

- В пропатченный x-ui встроен локальный HTTP control API (`internal/web/service/tgbot/tgbot_control.go`,
  запуск/остановка из `main.go`: `StartControlAPI()` / `StopControlAPI()`). Слушает `127.0.0.1:21600`.
- Наружу публикуется существующим nginx на порту подписки через скрытый prefix-location:
  ```nginx
  location ^~ /<CONTROL_PATH>/ {
      proxy_pass http://127.0.0.1:21600/;
      proxy_http_version 1.1;
      proxy_set_header Host $http_host;
      proxy_set_header X-Forwarded-Proto https;
      proxy_set_header X-Real-IP $remote_addr;
      proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
      proxy_set_header Connection "";
      proxy_read_timeout 65s;
      proxy_send_timeout 65s;
      client_max_body_size 2m;
  }
  ```
  Новые порты/сертификаты не требуются — используется существующий LE-сертификат и TLS-порт.
- Конфиг на каждом сервере: `/etc/x-ui/control-api.json` (chmod 600):
  ```json
  {
    "enabled": true,
    "listen": "127.0.0.1:21600",
    "name": "<SERVER_NAME>",
    "role": "master",
    "relay_url": ""
  }
  ```
  На ноде: `role: "node"`, `relay_url: "http://127.0.0.1:21601"`.
- **Relay через ноды:** в systemd-туннелях на мастере (`node-tunnel*.service`) к `ssh` добавляется
  `-R 127.0.0.1:21601:127.0.0.1:21600`; тогда на ноде `127.0.0.1:21601` ведёт к control API мастера
  через SSH-туннель. Если IP мастера заблокирован у клиента, приложение подключается к ноде и работает
  через relay (`proxyToMaster`). `authorized_keys` туннельного ключа с `restrict,port-forwarding,permitopen=...`
  разрешает такой remote-forward (проверено).
- **Локальный агент на ноде (Split Control Plane, этап 1):** `role=node` локально обрабатывает
  `/api/v1/health` и префикс `/api/v1/local/*`, остальные `/api/v1/*` проксирует мастеру. Локальные
  endpoints: `GET /local/status`, `/local/overview`, `/local/clients`, `/local/clients/{email}`,
  `/local/inbounds`, `/local/logs`, `/local/bans`, `/local/diagnostics`, `/local/security`, `/local/audit`,
  `/local/backup`; `POST /local/bans/unban`, `/local/actions/restart-xray|reload-nginx|reload-sub|renew-cert|system`.
  Они переиспользуют локальные handler'ы (локальная БД/логи/fail2ban/nginx/сертификат) и работают при недоступном мастере.
- **Авторизация локального агента:** токен проверяется онлайн через relay `GET /api/v1/verify-device` на мастере
  (мастер возвращает `{device:{id,name,created_at,last_seen}}`); при успехе SHA-256 токена и метаданные устройства
  кэшируются в локальном `/etc/x-ui/control-devices.json` (600). Если мастер недоступен, используется кэш (TTL 30 дней);
  если мастер ответил 401/403 — локальная запись удаляется. Приложение после входа вызывает `/local/status` на каждом
  нодовом endpoint'е, чтобы прогреть кэш; при выборе ноды с `master_reachable=false` переключается в локальный режим
  (обзор/клиенты только чтение, логи/баны/диагностика/локальные действия/обслуживание VPS).

## Авторизация

- Одноразовый код привязки: команда бота `/pair` (админ) или CLI `x-ui control-pair`.
  Код (8 символов, TTL 10 мин) хранится в `/etc/x-ui/control-pairing.json` (600), удаляется при использовании.
- `POST /api/v1/pair` `{code, device_name}` → `{token, device_id, ...}`; токен случайный 32 байта,
  в `/etc/x-ui/control-devices.json` (600) хранится только SHA-256 (`token_hash`), имя, даты, `revoked`.
- Все `/api/v1/*` кроме `/health` и `/pair` требуют `Authorization: Bearer <token>`.
  Есть rate-limit на попытки pairing (10 за 10 мин на IP).
- Отзыв: `GET /api/v1/devices`, `DELETE /api/v1/devices/{id}`, `POST /api/v1/pair-code` (новый код).
- Аудит: `/var/log/x-ui/tgbot-audit.log` строки `api device=<name>(<id>) action...`.

## API (v1)

- `GET /health` — публичный `{ok, role, name, hostname, version, time, master_reachable?}`.
- `GET /overview` — мастер (Xray, CPU, RAM, disk, load, online), targets (DNS/TLS/подписка),
  nodes (status/latency/CPU/RAM/heartbeat/error), `clients_count`, `bans_count`, `bot_settings`.
- `GET /clients`, `GET /clients/{email}` (включая `subscription_url`, `json_url`, `links`, `inbound_ids`).
- `POST /clients` `{email,name,total_bytes,expiry_time,limit_ip,tg_id,sub_id?,enable?,inbound_ids}`.
- `PATCH /clients/{email}` `{name?,enable?,total_bytes?,expiry_time?,limit_ip?,tg_id?}`.
- `DELETE /clients/{email}`.
- `POST /clients/{email}/reset-traffic|rotate-subid|rotate-uuid`.
- `POST /clients/{email}/presets` `{traffic_gb?,add_days?,reset_traffic?}`.
- `POST /clients/{email}/inbounds` `{inbound_ids}` (attach недостающих / detach лишних).
- `POST /clients/bulk` `{emails, action: reset|enable|disable|add7|add30|add90|delete}`.
- `GET /inbounds` — список inbound'ов.
- `POST /actions/restart-xray` `{node_id}` (`0` = мастер), `/actions/reload-nginx`,
  `/actions/reload-sub` (SIGHUP, асинхронно), `/actions/renew-cert` (acme.sh --renew --force,
  асинхронно, кулдаун 30 мин).
- `GET /logs?type=xui|nginx|acme&lines=...`.
- `GET /bans`, `POST /bans/unban` `{jail, ip}` (валидация IP и имени jail).
- `GET /settings`, `PATCH /settings` — тот же `botConfig` (timezone/quiet hours/digest/dashboard).
- `GET /devices`, `DELETE /devices/{id}`, `POST /pair-code`.
- `GET /backup` — бинарный `x-ui.db` (содержит секреты, только по админ-токену).
- `POST /backup/encrypted` `{password}` — `NLVPNBK1` + соль 16 Б + nonce 12 Б + AES-256-GCM (PBKDF2-HMAC-SHA256
  120000 итераций, AAD `NLVPNBK1`); `POST /backup/restore` `{password, data_b64}` — расшифровка, проверка SQLite,
  `/root/x-ui-backup-before-restore-<ts>`, замена БД и перезапуск x-ui через transient-unit `systemd-run`
  (обычный дочерний процесс убивается cgroup'ом при `systemctl stop x-ui`).
- `GET /history?hours=24` — сэмплы каждые 5 минут (до 7 суток) + текущий; `GET /audit?lines=200`;
  `GET /diagnostics` — сервисы/порты tcp+udp/сертификат/health-цели/ноды/баны/диск; `GET /security` — проверки
  SSH/UFW/fail2ban/прав конфигов/сертификата/панели/устройств/reboot; `POST /alerts/test` — тестовый алерт в Telegram;
  `PATCH /devices/{id}` `{name}`; `DELETE /nodes/{id}` — удалить ноду с inbound'ами/туннелем/ключом/health-целью;
  `POST /nodes/update-panel` `{id?}`/`{}` — обновить x-ui на нодах (panel API, при 403 SSH-фолбэк туннельным ключом мастера);
  `POST /actions/system` `{op: update|upgrade|cleanup|reboot}`; `GET /verify-device` (для локального агента ноды).
- `POST /clients/{email}/clone` `{new_email, name?}`; `POST /clients/{email}/rotate-all` — новые UUID/subId/пароль/auth/Reality-ключи;
  `PATCH /clients/{email}` и `POST /clients` поддерживают `limit_hwid`; в деталях/списке отдаётся `limit_hwid`.
- `PATCH /settings` дополнительно принимает `muted_events` `{event: unix_until}` — временная пауза уведомлений по типам
  (проверяется в `isEventEnabled`); `GET /settings` возвращает `muted_events` в `settings`.
- Увеличено ограничение тела JSON до 8 МиБ (restore/бэкапы); `POST/GET /actions/system` может занимать до 240 с.

## Android-приложение

- Нативная оболочка WebView + Java-мост (`AndroidBridge`) без AndroidX/Gradle-зависимостей:
  UI — один `assets/www/index.html` (+ офлайн `qrcode.min.js`), сеть — `HttpURLConnection` в Java,
  HTTPS-only. Токен шифруется AES-GCM ключом в Android Keystore и хранится в SharedPreferences.
- Сборка без Gradle: JDK 17 + Android SDK `platforms;android-35` + `build-tools;35.0.0`:
  `javac -source 8 -target 8 -bootclasspath android.jar`, `d8 --release --min-api 26`,
  `aapt2 link -A assets`, добавить `classes.dex`, `zipalign`, `apksigner sign` (v2/v3).
  Ключ подписи хранить отдельно (chmod 600); без него обновления APK не установятся поверх.
- Возможности: выбор доступного endpoint'а (master или ноды-relay), обзор/серверы/ноды,
  действия мастера, клиенты (CRUD, пресеты, сброс, ротация subId/UUID, inbounds, bulk),
  подписка/QR, fail2ban, логи, настройки бота, устройства/pairing, сохранение бэкапа БД.
- Ограничения: фоновые уведомления зависят от Doze и ограничений батареи; при блокировке всех IP
  серверов нужен отдельный relay/clean endpoint. APK проверен на HONOR (Android 15).

## Автоматическое добавление нового сервера (provisioning)

- API: `POST /api/v1/provision` (асинхронная задача), `GET /api/v1/provision/{id}` (статус,
  шаг, сообщение, лог), `GET /api/v1/provision` (последние задачи), `GET /api/v1/endpoints`
  (список публичных control API endpoint'ов из health-конфига — приложение подмешивает новые).
- Запрос: `name`, `remark`, `ip`, `ssh_port` (22), `ssh_user` (только `root`),
  `ssh_password` или `ssh_private_key`, `domain` (по умолчанию `<ip-dashed>.backname.io`),
  `sub_port` (0 = авто), `attach_main_client` (по умолчанию true), `add_to_balancer`.
  Пароль/ключ не логируются и не сохраняются; используются один раз.
- Требования к новому VPS: Ubuntu 22.04/24.04 x86_64, root SSH, ≥1 ГБ диска, ≥450 МБ RAM,
  домен уже резолвится на IP (для `backname.io` — автоматически), порты 443/8443/2096/панель/sub свободны.
- На мастере хранится шаблон БД ноды `/etc/x-ui/node-template.db` (chmod 600) — слепок
  настроек/схемы ноды (inbounds, routing, schema); при обновлении x-ui/схемы шаблон нужно обновить.
  Бинарник x-ui для нового сервера берётся из `/usr/local/x-ui/x-ui` мастера.
- Шаги задачи: SSH-подключение и preflight → генерация отдельного ed25519 ключа мастера и
  установка в `authorized_keys` (`restrict,port-forwarding,permitopen="127.0.0.1:<panel_port>"`),
  проверка входа по ключу → базовые пакеты/UFW/fail2ban/BBR/sysctl/journald/SSH hardening →
  загрузка бинарника и шаблона БД → генерация уникальных panelPort/webPath/subPort/subPath/домена,
  X25519 Reality-ключей, shortId, XHTTP path, Hysteria2 obfs, AWG server-параметров, API-токена
  scope `node-sync` (в БД только SHA-256), сброс трафика/IP-логов, смена логина/пароля панели,
  отключение 2FA и Telegram-бота → выпуск LE EC-384 сертификата acme.sh с pre/post-hook UFW и
  cron 4 раза/сутки → nginx (self-steal 127.0.0.1:8444, HTTPS-подписка, скрытый control-path) →
  запуск сервисов и проверка портов/panel API → на мастере создание tunnel unit с `-L` к панели и
  `-R 127.0.0.1:21601:127.0.0.1:21600`, `nodes` запись (http/127.0.0.1/tls_verify_mode=skip/all),
  ожидание `online` и импорта 4 inbound'ов, attach `main@nl-vpn`, обновление `bot-health.json`,
  опционально outbound `nl-backup-<slug>` в шаблоне Xray и рестарт Xray, очистка временных файлов.
- Приложение: «Серверы» → «+ Добавить сервер», форма, подтверждение, экран прогресса с шагами/логом
  (polling 1.5 с), после успеха — авто-обновление endpoint'ов и health.
- Автооткат: при ошибке задачи мастер удаляет созданную ноду и её inbound'ы/связи клиентов, systemd-туннель,
  SSH-ключи, запись в `/etc/x-ui/bot-health.json` и outbound балансировщика (если добавлялся).
- Ограничения: полный provisioning требует отдельного чистого VPS; при ошибке до создания ноды на самом VPS
  мастер не откатывает изменения на удалённом сервере (только master-side состояние).

## Первичная настройка первого сервера (bootstrap-master)

- APK содержит `assets/bootstrap/`: `x-ui-boot.gz` (пропатченный x-ui с подкомандой `bootstrap-master`),
  очищенный `master-template.db` (VACUUM, без реальных ключей/клиентов/адресов), `step1_base.sh`,
  `step2_configure.sh`, `step3_cert_nginx.sh`; нативный Java-мост использует JSch 0.2.18 (+eddsa)
  для SSH-подключения с паролем и загрузки файлов (asset → `cat > remote`).
- Экран «Первый сервер»: имя, IPv4, SSH-порт/логин/пароль root, опционально домен и Telegram bot token/chat ID.
  Пароль SSH не сохраняется и не пишется в лог. Приложение:
  1. `sshConnect` + preflight (Ubuntu/x86_64/диск/RAM/порты);
  2. загружает input JSON, скрипты, шаблон БД и `x-ui-boot.gz`;
  3. `step1_base.sh`: apt-пакеты, UFW (22,443/tcp,8443/tcp+udp,51820/udp,sub_port), fail2ban, BBR/fq,
     journald, logrotate, unattended-upgrades, генерация случайных panel/sub портов, путей, домена по умолчанию
     `<ip-dashed>.backname.io`, проверка DNS;
  4. `step2_configure.sh`: установка x-ui, копирование шаблона в `/etc/x-ui/x-ui.db` и `/etc/x-ui/node-template.db`,
     запуск `x-ui bootstrap-master -config /root/nl-boot-config.json -db ... -etc /etc/x-ui -data /root -out /root/nl-boot-result.json`,
     systemd unit + hardening;
  5. `step3_cert_nginx.sh`: acme.sh LE EC-384 (standalone :80 + UFW hooks + cron), nginx self-steal 127.0.0.1:8444,
     HTTPS-подписка и control API, запуск nginx/fail2ban/x-ui, проверка портов и `/api/v1/health`.
- `x-ui bootstrap-master` (`tgbot.RunBootstrapMaster`): обновляет settings (webPort/webBasePath/subPath/subDomain/subURI,
  tgBot* при наличии токена/чата, twoFactor off, свежие panelGuid/secret), переписывает 4 inbound'а с новыми
  Reality X25519 ключами/shortId/XHTTP path/Hysteria2 obfs/AWG server-параметрами, очищает старые токены/трафик,
  создаёт первого клиента `main@nl-vpn` через `ClientService.Create` (UUID/auth/AWG keys генерируются сервисом),
  обновляет логин/пароль панели через `panel.UserService.UpdateFirstUser`, пишет `control-api.json` (role master),
  `control-devices.json` (SHA-256 токена устройства; токен возвращается в результате), `bot-health.json`,
  `panel-credentials.txt` (600). Результат — JSON с endpoint, token, subscription_url.
- SSH-пароль root при первичной настройке НЕ отключается (чтобы не потерять доступ); пользователь может позже
  установить свой ключ и отключить пароль. Для доп. серверов мастер ставит ограниченный ключ и отключает пароль.
- В приложении при отсутствии токена показывается выбор «Первый сервер» / «У меня уже есть сервер»;
  дефолтные реальные endpoint'ы в APK отсутствуют.
- Настройки Telegram-бота/алертов в приложении: `GET /api/v1/settings` возвращает `settings` (тихие часы/дайджест/дашборд),
  `telegram` (`enable`,`token_set`,`chat_id`,`enabled_events`,`cpu_threshold`,`memory_threshold`) и
  `available_events`; `PATCH /api/v1/settings` принимает `tg_bot_enable`, `tg_bot_token` (пустой не перезаписывает,
  `clear_tg_bot_token` для очистки), `tg_bot_chat_id`, `tg_bot_events`, `tg_cpu`, `tg_memory`; при изменении
  параметров бота/событий панель и бот перезагружаются через SIGHUP (control API не прерывается).
- Приватный репозиторий приложения: `GilGameshx1/django-servers` (Kotlin/Compose: исходники, assets, APK и release);
  секреты и ключ подписи в репозиторий не входят, `SIGN_ENV` задаётся вне его. NL VPN Control удалён, рабочее
  приложение: только Django Servers.
- Обновления серверов: `GET /api/v1/update-schedule` возвращает `enabled`, `time` (UTC), `cpu_percent`, `servers`;
  `POST /api/v1/update-schedule` с `{enabled, time, cpu_percent}` применяет лимиты CPU/IO и расписание таймеров
  на мастере, VPN-нодах через SSH-ключи и relay-шлюзе через защищённый ключ (`schedule` в forced-command).

## Текущее состояние (x-ui v30 / Django Servers 0.7.0)

- **Control API:** привязка устройств по одноразовому коду, токены в виде SHA-256, ограниченный scope `backup`
  для `relay-backup`, локальный агент ноды, синхронизация устройств и шифрованные резервные копии.
  `PATCH /nodes/{id}` переименовывает VPN-ноду, `PATCH /server` - мастер, `POST /nodes/{id}/reconfigure-ip`
  переконфигурирует ноду под новый IP (dry-run и применение).
- **Relay:** relay-gateway для control API, health-цель Relay и алерты `relay.down`/`relay.up`, relay-watchdog
  (nginx, туннель, бэкап, сертификат, диск) и ежедневная шифрованная реплика БД мастера.
- **Обновление нод:** `update-panel` по SSH передаёт x-ui, `xray-linux-amd64`, `geoip.dat` и `geosite.dat`.
- **Django Servers 0.7.0:** установка первого сервера с нуля, подбор SNI, локальный режим ноды, in-app и фоновые
  уведомления, обновление APK через relay с проверкой SHA-256, роли серверов (мастер, VPN-нода, relay),
  переименование серверов, смена IP с переконфигурацией, SSH-ключ RSA 3072 в приложении с сохранением файлов,
  расписание обновлений серверов, список изменений, периодическая проверка обновлений раз в 6 часов.
- **Встроенный x-ui:** `x-ui-boot.gz` в APK обновлён до v30 (расписание обновлений, лимиты CPU/IO);
  в assets добавлены `ip_reconfigure.py` и `nl_apply_update_schedule.sh`.
- **Устранение конфликта 21601:** на нодах `ClientAliveInterval 10`, `ClientAliveCountMax 2`; на мастере
  `ServerAliveInterval 10`, `ServerAliveCountMax 2`, `RestartSec=30` для `node-tunnel*.service`.
- История версий v19-v29 и APK 1.5-2.5: `references/android-changelog.md` (читать только нужный раздел).
