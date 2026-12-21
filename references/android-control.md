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
- Ограничения: APK не проверялся на реальном устройстве, если оно не подключено по adb;
  при блокировке всех IP серверов нужен отдельный relay/clean endpoint.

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
- Приватный репозиторий приложения: `GilGameshx1/nl-vpn-control` (source + assets + APK + release); секреты и
  ключ подписи в репозиторий не входят, `SIGN_ENV` задаётся вне его.
## Доработки v19 / APK 1.5

- **Приложение (Android, WebView + Java):**
  - диагностика (`/diagnostics`) с исправленной проверкой UDP-портов (`ss -lun`, local address = `fields[3]`);
  - обслуживание VPS (apt update/upgrade/cleanup/reboot);
  - проверка безопасности (`/security`), вкладка аудита с фильтром и скачиванием логов (`saveTextFile`);
  - история 24 ч и SVG-графики CPU/RAM/диск/online; офлайн-кэш overview/clients в SharedPreferences;
  - блокировка приложения PIN/биометрией (`KeyguardManager`, `getAppLock/setAppLock`), подтверждение при возврате;
  - редактор клиента (лимит HWID, дата/время окончания или «Бессрочно»), клонирование, ротация всех секретов;
  - резервные копии: обычная, зашифрованная (`saveEncryptedBackup`) и восстановление через SAF
    (`AndroidBridge.pickFile`/`getPickedFile` → `POST /backup/restore`);
  - ноды: версия, обновление x-ui, удаление с очисткой, массовые действия (restart Xray/reload nginx/renew cert/update/diagnostics),
    замер задержки;
  - Telegram: тестовый алерт, mute по типам событий (1ч/8ч/24ч/снять), QR кода `/pair`, переименование устройств;
  - локальный режим ноды при `master_reachable=false`; прогрев кэша устройства на нодах;
  - SSH-усиление первого сервера: добавление публичного ключа и отключение пароля через
    `/etc/ssh/sshd_config.d/99-nl-hardening.conf` с проверкой `sshd -t` и откатом при ошибке.
- **Проверки на реальных серверах:** новые endpoints мастера и ноды, локальный агент ноды (статус/обзор/клиенты/логи/диагностика/безопасность),
  кэш устройства на ноде, создание/редактирование/клонирование/ротация/удаление временного клиента, полный цикл
  зашифрованный бэкап → восстановление с перезапуском x-ui, `actions/system op=update`, обновление нод `via=ssh`.
- **Ограничения:** полный bootstrap на реальном новом VPS ещё не выполнялся; relay-сервер/gateway и свой домен — позже;
  горячий standby/Raft не реализованы; автообновления APK и фоновых push-уведомлений нет (алерты в Telegram);
  восстановление БД только на мастере; в локальном режиме ноды изменения клиентов/настроек недоступны.
## In-app алерты, инструкция и подбор SNI (v20 / APK 1.6)

- **In-app алерты:** файл `/etc/x-ui/app-alerts.json` (600, до 300 записей, 30 дней) хранит
  `{id,time,type,title,text,severity,source,host}`. Постоянный подписчик eventbus `app-alerts`
  (`tgbot.HandleAppEventAlert` в `web.go`, не зависит от Telegram-бота) пишет `login.attempt`,
  `cpu.high`, `memory.high`, `node.down/up`, `xray.crash`, `outbound.down/up`.
  Фоновый монитор control API (`appAlertsLoop`: через 15 с и далее раз в минуту, работает и на ноде)
  проверяет health-цели (`dns.issue`, `cert.expiring`, `subscription.down/up`), диск, reboot-required,
  срок/трафик клиентов, новые баны fail2ban; cooldown/дедупликация, состояние down→up.
  API: `GET /api/v1/alerts?limit=150` (или `/local/alerts`), `POST /api/v1/alerts/clear`
  (`/local/alerts/clear`), `POST /api/v1/alerts/test` (`/local/alerts/test`; создаёт алерт в приложении,
  в Telegram отправляет только если бот запущен). Настройки: `PATCH /settings`
  `app_alerts_disabled`, `app_alert_events` (пустой список = все; 17 доступных типов в `available_alert_types`);
  `muted_events` действует на оба канала.
- **Android:** колокольчик в шапке с бейджем непрочитанных (`alerts_seen` в SharedPreferences),
  центр уведомлений (фильтры, тест, очистка), блок последних алертов на дашборде, настройки типов;
  опрос каждые 30 с при открытом приложении; кэш последних алертов. Фоновый push без FCM не реализован —
  события доставляются при следующем открытии/полинге или в Telegram.
- **Инструкция в приложении:** кнопка «?» в шапке, карточка на welcome, ссылки в форме первого сервера,
  логине, настройках/локальном режиме; разделы: VPS/порты, домен и SNI, что делает bootstrap, Telegram,
  после настройки, подключение к существующему серверу (`/pair`, URL API), troubleshooting.
- **SNI/домен при первичной настройке:** пресеты `backname.io` (рекомендуется), `traefik.me` (резерв),
  «Свой домен»; поле «Домен / SNI» + «Проверить DNS» + «Подобрать SNI». DNS проверяется на телефоне
  через Java-мост `AndroidBridge.resolveHost` (`InetAddress.getAllByName`); показываются кандидаты
  с DNS OK/другим IP/не резолвится, можно проверить свой домен и выбрать лучший. До старта bootstrap
  приложение проверяет соответствие домена IP; зоны sslip.io/nip.io/duckdns.org помечаются как
  блокируемые DPI (предупреждение). В provisioning-форме — кнопка «Подобрать SNI» и проверка домена.
  Домен используется как `subDomain/subURI`, `realitySettings.serverNames/serverName`,
  `tlsSettings.serverName` Hysteria2, `xhttpSettings.host` и `server_name` nginx (SNI = self-steal домен).
  `step3_cert_nginx.sh` при ошибке acme.sh печатает хвост лога и подсказку про порт 80/домен; preflight проверяет 80/tcp.
- **Ограничения:** смена домена/SNI уже настроенного сервера одной кнопкой не реализована (выбор и проверка —
  до настройки); полный bootstrap на реальном новом VPS ещё не проверялся; relay-gateway/standby отложены.
## Состояние всех серверов (v21 / APK 1.7)

- `NodeService.probe` парсит `disk` из удалённого `/panel/api/server/status` (поле `obj.disk.current/total`) и пишет
  `disk_pct` в таблицу `nodes` (GORM AutoMigrate добавляет колонку при старте); `HeartbeatPatch`/`UpdateHeartbeat`/`NodeView`
  расширены `disk_pct`.
- `/api/v1/overview` для каждой ноды отдаёт `cpu_pct`, `mem_pct`, `disk_pct`, `online_count` (OnlineCount по GUID ноды),
  `client_count`, `latency_ms`, `status`, `panel_version`, `xray_state`; master — `cpu_pct`, `mem_used/mem_total`,
  `disk_pct`, `online`, `clients_count`.
- В приложении блок «Все серверы · CPU / RAM / Диск / Online» на дашборде и во вкладке «Серверы»: карточки мастера и всех
  нод с 4 метриками; в «Управление нодами» карточки также показывают CPU/RAM/Диск/Online.
## Исправления после аудита (v22 / APK 1.8)

- **Android 15 edge-to-edge:** MainActivity оборачивает WebView в FrameLayout и применяет WindowInsets
  (`systemBars | displayCutout`), поэтому шапка больше не залезает под статус-бар; для API < 30 задаются
  тёмные цвета status/navigation bar; внешние переходы WebView разрешены только для http/https/mailto/tel.
- **Привязка без Telegram-бота:** первый сервер автоматически привязывает текущее устройство. Второе устройство
  добавляется через «Настройки → Устройства → Создать код» (API работает без бота) или по QR. На экране привязки
  есть «Получить код по SSH»: JSch подключается к серверу по root-паролю, выполняет `x-ui control-pair` и
  подставляет код; пароль не сохраняется. Вручную: `x-ui control-pair` на сервере.
- **SSH-баннер:** добавлен PrefetchSocketFactory: сокет сначала читает баннер сервера (до 2 с), потом JSch
  отправляет свой. Нужен для VPS, где стандартные клиенты зависают на banner exchange, если отправить баннер
  первыми (лечится и локально через ProxyCommand, читающий баннер до клиента).
- **Старт:** boot отложен на 30 мс, иконки шапки успевают отрисоваться до синхронных сетевых вызовов моста.
- **Nginx control API:** `client_max_body_size 16m`, `proxy_read_timeout 260s`, `proxy_send_timeout 260s`
  (иначе восстановление БД >2 МБ и `apt upgrade` обрывались). Исправлено в live-конфигах мастера/нод и шаблонах
  `step3_cert_nginx.sh`/`provNginxScript`.
- **Прочее:** ACME-аккаунт для новых установок `admin@<домен>`; `controlLocalMaxAge` 7 дней; cooldown алертов
  fail2ban 6 часов на IP; старые алерты очищены. Аудит серверов: сервисы active, UFW/fail2ban active, панель
  и control API только на loopback, права конфигов 600, SSH root только по ключу, сертификаты валидны.
## Проверка установки с нуля (v25 / APK 1.9)

- В APK добавлен `assets/bootstrap/xray-bundle.tar.gz` (`bin/xray-linux-amd64`, `geoip.dat`, `geosite.dat`);
  `step2_configure.sh` распаковывает его в `/usr/local/x-ui/bin`. Без этого на чистом VPS Xray не запускался
  (`open bin/.config-*.tmp: no such file or directory`).
- `step2` останавливает x-ui и удаляет `-wal/-shm` перед заменой БД (повтор после ошибки). `step3` переиспользует
  существующий валидный сертификат для того же домена (проверка `openssl -checkend 2592000` и subject).
- Ubuntu 24.04: в `nginx.conf` уже есть `ssl_protocols` и `ssl_prefer_server_ciphers`; `nl-tuning.conf` теперь
  содержит только `server_tokens`, `ssl_session_tickets`, `ssl_session_cache`, а `nginx.conf` правится sed.
  То же исправлено в `provNginxScript` для новых нод.
- Xray 26.7.28: Hysteria2 `certificates[].ocspStapling` должен быть числом (`0`), не bool. Исправлено в
  `tgbot_bootstrap.go`; provisioning уже писал `0`.
- AmneziaWG 3.1 с `headerProtectionKey`: все `S1..S4` должны быть >= 12 (при нарушении IPC error -22).
  `provAWGRandomS()` даёт уникальные значения 15..80/60/32 и используется в bootstrap и provisioning.
- В provisioning новых нод мастер также загружает xray/geo-базы в `/usr/local/x-ui/bin`.
- Android: `bridgeOut` читает `output_b64` (раньше читал `body_b64`, из-за чего `sshExec` всегда возвращал пустую
  строку); `sshExec` передаёт скрипт как base64-аргумент (`printf %s '<b64>' | base64 -d | bash -s`);
  `getDeviceName()` возвращает Honor/realme/Samsung/Xiaomi/Pixel; имя используется при первом сервере и pairing.
- SSH-сервер нового VPS может не отвечать, если клиент отправляет баннер первым: `PrefetchSocketFactory` в
  MainActivity читает баннер сервера до подключения JSch. Для локального OpenSSH помогает ProxyCommand,
  который сначала читает баннер и только потом передаёт клиентский.
- Проверено на чистом Ubuntu 24.04 VPS: установка из приложения без Telegram-бота прошла (после исправлений),
  подписка 4 ссылки, `/pair` и `/pair-code` работают, xray/nginx/fail2ban active, сертификат LE валиден.
- Новый тестовый сервер пока standalone-мастер; позже переделать под relay/точку входа.
## Relay-gateway, фон, синхронизация и закрытие рисков (v26 / APK 2.0)

- **Relay-gateway:** отдельный VPS с LE-сертификатом домена `<RELAY_DOMAIN>`, nginx на 443 проксирует
  `/_nlctl_a7k9p3/` на `127.0.0.1:21601`. SSH-туннель на relay (`master-tunnel.service`) поднимает
  `-L 127.0.0.1:21601:127.0.0.1:21600` к мастеру по отдельному ключу; на мастере ключ ограничен
  `restrict,port-forwarding,permitopen="127.0.0.1:21600"`. UFW только 22/tcp и 443/tcp; root SSH только по ключу.
  Мастер отдаёт relay в `GET /api/v1/endpoints` через `/etc/x-ui/control-extra-endpoints.json` (600).
- **Шифрованная реплика бэкапа на relay:** отдельное устройство `relay-backup` на мастере; на relay в
  `/etc/nl-relay` (600) токен и пароль; systemd timer раз в сутки дергает `POST /api/v1/backup/encrypted`
  через туннель и сохраняет `NLVPNBK1` в `/var/backups/nl-vpn/` (600, 14 дней). Автоматический leader failover
  не делается, переключение мастера ручное; нужен свой домен/DNS для устойчивого standby.
- **Фоновые уведомления Android:** `AlertJobService` (JobScheduler, период 15 мин, persisted, сеть любая),
  канал `nlvpn_alerts`, разрешения `POST_NOTIFICATIONS`, `ACCESS_NETWORK_STATE`, `RECEIVE_BOOT_COMPLETED`.
  Job читает токен из Keystore-префов и endpoint'ы, запрашивает `/api/v1/alerts`, сравнивает `notified_alert_id`,
  показывает системное уведомление. Doze/батарея производителя может задерживать job, Telegram остаётся быстрым каналом.
  Важно: `ACCESS_NETWORK_STATE` обязателен для JobScheduler с `NETWORK_TYPE_ANY`, без него SecurityException.
- **Синхронизация устройств:** мастер копирует `/etc/x-ui/control-devices.json` (SHA-256 и метаданные) на ноды
  при pair/revoke/rename и периодически каждые 5 минут по SSH туннельными ключами; локальный офлайн-кэш ноды
  теперь сразу знает об отзыве.
- **Локальный restore на ноде:** `POST /api/v1/local/backup/encrypted` и `/local/backup/restore` в `serveNodeLocal`;
  приложение в локальном режиме ноды разрешает шифрованный бэкап и восстановление.
- **Проверено:** relay health через публичный HTTPS возвращает мастер; `/endpoints` содержит Relay; фоновый job
  показывает уведомление; pair/revoke синхронизируются на обе ноды; локальный encrypted backup/restore (неверный
  пароль) на ноде работают; relay SSH только по ключу.
- **Relay в health-целях (v27 / APK 2.1):** в `/etc/x-ui/bot-health.json` добавлена цель `Relay` с портом 443 и пустым
  subscription_url; `handleEndpoints` не добавляет `:443` к URL; `runAppAlertsChecks` проверяет relay API health
  (`/_nlctl_a7k9p3/api/v1/health`) и пишет `relay.down`/`relay.up`; в приложении есть подписи этих событий.
  В ACME-конфиге relay `Le_ReloadCmd` очищен от `systemctl reload x-ui`.
- **APK 2.2:** в окне шифрованного бэкапа есть генерация пароля, копирование и `AndroidBridge.shareText` (системное меню
  share с готовой записью для менеджера паролей). Окно успеха первого сервера подсвечивает необходимость добавить
  SSH-ключ; закрытие без усиления требует повторного подтверждения.
- **APK 2.3 / x-ui v28:**
  - `relay-backup` получил ограниченный scope `backup`: middleware control API разрешает такому токену только
    `POST /api/v1/backup/encrypted`; остальные `/api/v1/*` возвращают 403. Поле `scope` хранится в
    `/etc/x-ui/control-devices.json` и синхронизируется на ноды.
  - `update-panel` по SSH теперь передаёт на ноды не только бинарник x-ui, но и `xray-linux-amd64`, `geoip.dat`,
    `geosite.dat` из `/usr/local/x-ui/bin` мастера, затем перезапускает x-ui. Обычные устройства и relay-backup
    остаются в `control-devices.json` с корректными правами.
  - Relay-watchdog: `/usr/local/sbin/nl-relay-watchdog.py`, `nl-relay-watchdog.service` и `.timer` (каждые 2 мин).
    Проверяет `nginx`, `master-tunnel`, `fail2ban`, `http://127.0.0.1:21601/api/v1/health`, свежесть и заголовок
    `NLVPNBK1` последнего бэкапа (`BACKUP_MAX_AGE_H=26`), срок сертификата (14 дней) и заполнение диска (90%).
    Состояние в `/var/lib/nl-relay-watchdog/state.json`; алерты и восстановления отправляются в Telegram через
    `/etc/nl-relay/watchdog.conf` (600), повтор проблемы не чаще раза в 6 часов, первый запуск присылает сводку.
  - Автообновление APK через relay: на relay в nginx добавлен скрытый статический путь `/_nlupd_<hidden>/` с
    `update.json` (`versionCode`, `versionName`, `url`, `sha256`, `size`, `notes`) и APK. Приложение проверяет
    `update.json` при запуске и вручную в настройках, сверяет `versionCode`, скачивает APK фоновым потоком,
    проверяет SHA-256, показывает прогресс и открывает системный установщик через собственный `ApkProvider`
    (`REQUEST_INSTALL_PACKAGES`, `ACTION_MANAGE_UNKNOWN_APP_SOURCES`). URL и SHA-256 проверяются на стороне JS.
  - В приложении v2.3: секция «Обновление приложения» в настройках (в обычном и локальном режиме), прогресс
    скачивания, понятные ошибки, уведомление при доступном обновлении. Версия `versionCode=14`.
  - Офлайн-расшифровка бэкапа: `scripts/nlvpnbk-decrypt.py` (PBKDF2-HMAC-SHA256 120000, AES-256-GCM, AAD
    `NLVPNBK1`), проверка заголовка SQLite и прав 600. Проверен на реальном бэкапе relay.
  - Ручной сценарий восстановления/переноса мастера и ограничения описан в `references/master-failover.md`.
  - Проверка захламления: journald ограничен `SystemMaxUse=200M`, `MaxRetentionSec=14day` на всех серверах,
    x-ui/acme/nginx логи ротируются, бэкапы relay хранятся 14 дней, на мастере оставлены исходный бинарник и
    5 последних обновлений; APK обновления на relay один файл (~45 МБ).
- **APK 2.4 / x-ui v28 в сборке:**
  - Кнопка «Назад» в Android сначала вызывает `window.handleAndroidBack()`: если открыто модальное окно,
    оно закрывается; иначе используется история WebView или выход из приложения. Escape на внешней клавиатуре
    закрывает окно так же.
  - В `index.html` добавлены `role="dialog"`, `aria-modal`, `aria-labelledby`, `aria-current` для вкладок,
    `role="status"` и `aria-live` для тостов, подписи для экранных дикторов, видимый `:focus-visible`, связь
    подписей с основными полями, `color-scheme: dark`, `touch-action: manipulation`, `overscroll-behavior: contain`
    для модальных окон и `prefers-reduced-motion`. Блокировка прокрутки под окном, возврат фокуса после закрытия.
  - Оптимизации: прогрев локального агента ноды выполняется один раз на endpoint и запускается после
    отрисовки дашборда, список прогретых нод сбрасывается при выходе; уведомления обновляются при возврате
    приложения из фона. На старте убраны повторный запрос обзора и загрузка inbound до открытия вкладки
    клиентов; список серверов обновляется в фоне.
  - Исправлены формулировки: «Тест в приложении», «мастер недоступен» вместо «relay нет», русские сообщения
    об ошибках скачивания APK, длинные тире заменены на короткие.
  - В `assets/bootstrap/x-ui-boot.gz` обновлён бинарник до v28 (scope `backup`, обновление нод вместе с Xray
    и geo-базами). Номер версии: `versionCode=15`, `versionName=2.4`.
