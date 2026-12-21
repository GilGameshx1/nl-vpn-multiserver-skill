# Android-приложение: история версий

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

## Смена IP, переименование серверов и SSH-ключ (v29 / APK 2.5)

- **Control API v29:** добавлены `PATCH /api/v1/nodes/{id}` `{name}` (переименование ноды и health-цели),
  `PATCH /api/v1/server` `{name}` (запись `name` в `/etc/x-ui/control-api.json`, обновление runtime и health-цели),
  `POST /api/v1/nodes/{id}/reconfigure-ip` `{new_ip,new_domain?,dry_run?}`. В `/overview` добавлены `domain` и `ip`
  мастера и нод, в `/health` - `domain` и `ip` мастера. После переименования и переконфигурации сбрасывается кэш health.
- **Скрипт `ip_reconfigure.py`:** запускается на сервере (мастер - через SSH из приложения, нода - через API мастера
  и туннельный ключ). Проверяет новый IPv4, домен и DNS, делает резервную копию БД/nginx/health/cert,
  перевыпускает сертификат при смене домена (acme.sh standalone, UFW 80/tcp, pre/post hooks), обновляет
  nginx `server_name`, settings (`subDomain`, `subURI` и др.), stream settings inbounds, `bot-health.json`,
  `install-result.env`, перезапускает x-ui и проверяет `/api/v1/health`; при ошибке восстанавливает копию.
  Есть режим `dry_run`. Для своего домена домен сохраняется, для backname.io создаётся из нового IP.
- **Мастер-сторона для ноды:** после успешного скрипта на ноде control API обновляет stream settings inbounds
  ноды на мастере, health-цель и URL подписки, перенаправляет `node-tunnel*.service` на новый IP,
  перезапускает туннель и проверяет локальный порт.
- **Android 2.5:**
  - роли серверов и пояснения: мастер (панель, подписка, VPN), VPN-нода (трафик и резервная подписка),
    relay-шлюз (только управление); исправлена путаница с подписями точек входа;
  - модальное окно «Сменить IP сервера» с предупреждениями о подписках, проверкой DNS и отдельным напоминанием
    обновить relay-туннель после смены IP мастера;
  - переименование мастера и нод из карточек серверов;
  - SSH-ключ RSA 3072: генерация в `MainActivity` через JSch `KeyPair`, публичный ключ в UI, приватный шифруется
    Android Keystore (`encryptToken`), сохранение публичного/приватного файла через `ACTION_CREATE_DOCUMENT`
    (`requestSaveSshKey`/`getSshSaveResult`), вход по сохранённому ключу (`sshConnectSavedKey`) в восстановлении
    доступа и при смене IP мастера; объяснение для новичков в инструкции и окнах;
  - список изменений «Что нового» (`APP_CHANGELOG`) и периодическая проверка обновлений раз в 6 часов
    (`update_last_check`, `update_notified_version`) с уведомлением только при новой версии;
  - встроенный `x-ui-boot.gz` обновлён до v29.
- **Проверено:** API переименования мастера и ноды с возвратом имён; dry-run переконфигурации ноды; сборка и запуск
  APK 2.5 на HONOR, роли серверов, список изменений, генерация SSH-ключа и открытие системного выбора файла.
