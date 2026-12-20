# Telegram-бот 3x-ui: доработки и эксплуатация

Бот включается только на мастере (`tgBotEnable=true`, `tgBotChatId=<ADMIN_CHAT_ID>`,
`tgLang=ru-RU`); на нодах — `tgBotEnable=false` (иначе второй polling → 409 Conflict).
Один админ-чат, отдельный чат для алертов не создаётся. Токен и chat ID в БД/`creds/*.env`,
в репозиторий не коммитить.

## Встроенные возможности

- Команды: `/start`, `/help`, `/status`, `/id`, `/usage`, `/inbound`, `/nodes`, `/restart`,
  `/clearall`.
- Меню админа: серверная статистика, отчёт по трафику, все клиенты, все inbound'ы,
  онлайн, исчерпанные, бэкап, логи банов, подписка/ссылки/QR, добавить клиента,
  серверы и сертификаты, балансировщик.
- Карточка клиента: трафик/срок/IP-лимит, сброс трафика/срока, IP-лог/лимит, TG-привязка,
  подключения (attach/detach), QR, все подключения, включить/выключить, удалить.
- События: `login.attempt`, `cpu.high`, `memory.high`, `node.down`, `node.up`,
  `xray.crash`, `outbound.down`, `outbound.up`; ежедневный отчёт `@daily`.

## Реализованные доработки (что искать в исходниках)

Файлы: `internal/web/service/tgbot/tgbot_*.go` (новые: `tgbot_nodes.go`,
`tgbot_extras.go`, `tgbot_master.go`, `tgbot_scheduler.go`, `tgbot_fail2ban.go`,
`tgbot_client_tools.go`, `tgbot_improvements_test.go`, `tgbot_features_test.go`),
`internal/web/translation/*.json`, `internal/web/job/node_heartbeat_job.go`.

1. **Добавление клиента сразу во все подключения**
   - В меню выбора inbound'ов кнопка «🌐 Все подключения (N)»; в attach-пикере
     «✅ Выбрать все» / «⬜ Снять все» / «✅ Готово». AmneziaWG включён в список.
   - В подписке/ссылках/QR то же «Все подключения» + пагинация.
2. **После создания клиента** приходит только **основная подписка** — одно сообщение:
   URL + кнопки «🌐 Все подключения», «QR-код», «📦 ZIP со всеми QR». Автоматически
   отдельные ссылки/QR не отправляются (и для enabled, и для disabled клиента).
3. **Имя клиента** — поле «🏷 Имя» в черновике (хранится в `comment`), показывается в
   списке «Все клиенты» и карточке; email/ID остаётся уникальным для ссылок.
4. **«Все клиенты»** открывает сразу список клиентов по именам (с пагинацией), без
   выбора inbound'а.
5. **QR-код** (в подписке и карточке клиента) отправляет только основной QR подписки
   + подписную ссылку в подписи; все отдельные QR — через ZIP.
6. **Удаление клиента** — кнопка «🗑 Удалить клиента» в карточке с подтверждением
   (Отмена возвращает карточку); удаляет со всех inbound'ов/нод, чистит трафик/IP-логи,
   пишет audit. В карточке также есть кнопки «QR-код» и «🌐 Все подключения».
7. **Черновики per-chat**: `clientDraft` в `draftStore` по chat ID (не глобальные
   переменные); `StopBot` очищает.
8. **Локализация**: все новые строки в `tgbot.extra.*`/`tgbot.commands.nodesDesc` во
   всех `translation/*.json`; `I18nBot` возвращает `""`, если ключа нет — проверять
   скриптом сопоставления ключей.
9. **`/nodes`, кнопка «🖥 Серверы и сертификаты» и пункт «Состояние сервера»** в главном
   меню показывают единую сводку по всем серверам: локальный мастер (Xray state/version,
   load average, uptime, RAM, диск, onlines, TCP/UDP), по каждому серверу — DNS, TLS-
   сертификат/дни, HTTP-статус и число ссылок подписки, таблица нод (online/latency/
   CPU/RAM/heartbeat/error), кнопки обновления, балансировщика и перезапуска Xray
   мастера/ноды с подтверждением.
   Конфиг целей: `/etc/x-ui/bot-health.json` (chmod 600, не в git):
   ```json
   [{"name":"<NODE_NAME>","domain":"<DOMAIN>","port":<SUB_PORT>,"ip":"<NODE_IP>",
     "subscription_url":"https://<DOMAIN>:<SUB_PORT>/<SUB_PATH>/<SUB_ID>"}]
   ```
10. **Health-монитор** (через 30 с после старта, далее каждые 6 ч): алерты в тот же
    админ-чат по сертификату ≤21 дн., недоступности/восстановлению подписок, DNS mismatch,
    диску ≥80%, reboot-required, истечению ≤3 дн./остатку трафика ≤20% клиентов, новым
    банам fail2ban. Антиспам-кулдауны в памяти; после рестарта бота возможен повтор
    алерта.
11. **Балансировщик**: кнопка «⚖️ Балансировщик» — live status `nl-balancer`,
    override/selected, переключение `nl-main`/`nl-backup`/`nl-backup-ger`/auto.
12. **Подключения существующего клиента**: список 12 inbound'ов, toggle, attach all /
    detach all; синхронизация на ноды.
13. **Пагинация** списков клиентов (по 12) для всех меню.
14. **QR/ZIP**: локальный fetch подписки `127.0.0.1:2096`, QR с подписью
    (протокол/сервер), ретраи при Telegram 429, ZIP с `links.txt` и QR подписки/ссылок.
15. **Бэкапы**: `tgBotBackup` остаётся `false`; ручная кнопка Backup показывает
    предупреждение о незашифрованных секретах БД и требует подтверждения. Не отправлять
    `x-ui.db` в открытом виде в облако/чат без шифрования.
16. **Безопасность/аудит**: неудачные login-попытки ограничены по IP (1 раз/5 мин),
    действия админа пишутся в `/var/log/x-ui/tgbot-audit.log` (logrotate).
17. **Визуализация карточек**: прогресс-бары трафика клиента, RAM/диска мастера,
    CPU/RAM нод (`progressBar`), цветовые индикаторы сертификатов (✅/🟡/🔴).
18. **Кнопки копирования Telegram (`copy_text`)**: подписка/JSON, QR-подпись,
    отдельные ссылки (до 12 кнопок на сообщение, только текст ≤256 байт),
    подписка из карточки клиента. `copyTextButton` при слишком длинном тексте
    ставит fallback `noop`.
19. **Действия мастера** (`tgbot_master.go`, кнопка «🛠 Действия мастера» в `/nodes`):
    - `reload_nginx`: `nginx -t` + `systemctl reload nginx`;
    - `reload_sub`: подтверждение → через 2 с `SIGHUP` собственному процессу
      (main.go останавливает web/sub-server и перезапускает их и бота; Xray не
      трогается; `systemctl reload x-ui` = USR1 только Xray — не использовать для
      перечитывания настроек sub-server);
    - `renew_cert`: подтверждение → `acme.sh --renew -d <domain> --ecc --force`
      (домен/срок читаются из `/root/cert/selfsteal/fullchain.pem`), кулдаун 30 мин,
      при ошибке повтор через 5 мин, таймаут 180 с; acme.sh сам делает nginx reload
      и `systemctl reload x-ui` (USR1);
    - `logs`: меню x-ui (фильтр error/warn/crit/panic/fatal/fail/locked/deadline/
      unavailable/refused/timeout), nginx error.log, acme.sh.log; HTML-escape,
      хвост ≤15 строк и ≤3200 байт; кнопка обновления;
    - `check_now`: принудительный сброс кэша health-проверок и обновление дашборда.
    Все действия пишутся в `/var/log/x-ui/tgbot-audit.log`.
20. **Переименование клиента**: кнопка «✏️ Имя» в карточке → состояние
    `awaiting_rename` + `renameTargets[chatId]` → текст 1–64 символа без
    управляющих символов → `UpdateByEmail` с сохранением всех полей (имя в
    `comment`); `-`/пусто отменяет. Состояние и цель очищаются при любом callback
    и команде.
21. **Алерты node.down/up** содержат inline-кнопки: «Серверы» (`nodes_menu`),
    «Проверить» (`health_check_now`), для down — «Перезапустить Xray»
    (`node_restart_ask <nodeId>`).
22. **Оптимизация/надёжность**: health-проверки `checkAllHealthTargets`
    параллельны и кэшируются на 20 с (`getHealthChecks(force)`); `SendMsgToTgbot`
    — 4 попытки, 429 с `retry_after`, сетевые ошибки с backoff до 8 с; устаревшие
    callback-ответы и `message is not modified` игнорируются без warning.
23. **Debounce heartbeat нод** (`internal/web/job/node_heartbeat_job.go`):
    таймаут 6 с, `offline` только после 3 неудачных probe подряд; одиночные
    задержки канала не вызывают `node.down/up` (`node_heartbeat_debounce_test.go`).
24. **Тихие часы и суточный дайджест** (`tgbot_scheduler.go`): конфиг
    `/etc/x-ui/bot-settings.json` (chmod 600, не в git):
    ```json
    {
      "timezone": "+07:00",
      "quiet_hours_enabled": true,
      "quiet_start": "23:00",
      "quiet_end": "08:00",
      "digest_enabled": true,
      "digest_time": "09:00",
      "dashboard_enabled": true,
      "dashboard_interval_minutes": 30,
      "pin_dashboard": true
    }
    ```
    `timezone` — смещение `+HH:MM` или IANA; пусто = `timeLocation` панели.
    В тихие часы `notifyAdmins`/`sendNotification` складывают уведомления в
    ограниченную очередь (200) вместо отправки; админские уходят в утренний
    дайджест, клиентские — после окончания тихих часов. Дайджест в `digest_time`
    (и вручную `/digest`/кнопка): серверы/ноды, клиенты (≤3 дн./мало трафика),
    баны fail2ban, счётчики событий, отложенные уведомления. При `digest_enabled`
    `SendReport` (@daily) не дублируется. Состояние (`last_digest_date`,
    `pinned_messages`) — `/etc/x-ui/bot-state.json` (600).
25. **Закреплённый дашборд:** `updatePinnedDashboard` создаёт/закрепляет
    сообщение-дашборд (`PinChatMessage`) и обновляет его каждые
    `dashboard_interval_minutes` через edit; `message_id` хранится в state-файле,
    при ошибке редактирования создаётся новое закреплённое сообщение. Старт
    планировщика — `StartBotScheduler` в `Start()`, остановка — в `StopBot()`.
26. **Scoped-команды и меню:** `trySetBotCommands` задаёт `all_private_chats`
    клиентский набор (`start,mysub,usage,id,help`) и `BotCommandScopeChat` для
    каждого админа (`start,help,status,id,usage,mysub,inbound,nodes,bans,bulk,digest,restart,clearall`).
    Inline-меню админа/клиента различаются (`SendAnswer`).
27. **«Моя подписка»** (`tgbot_client_tools.go`): `/mysub`/кнопка
    `client_my_sub`; карточка привязанного по `tgId` клиента, ссылка, copy_text,
    QR/ссылки/ZIP, список при нескольких клиентах. Все клиентские callback'ы с
    email (`client_*_links`, `client_qr_zip`, `client_my_sub_*`) проверяют
    владельца (`userOwnsEmail`); `decodedData` декодирует hashStorage и для
    не-админов.
28. **Пресеты и ротация:** `client_presets` — трафик 10/50/100/200/500/1024 GB/∞,
    срок +7/+30/+90/+365 дн./∞, сброс трафика, `rotate_sub_ask/do`
    (`uuid.NewString` в `SubID` + очистка IP-логов) и `rotate_uuid_ask/do`
    (новый UUID) с подтверждением, предупреждением и аудитом.
29. **Массовые операции:** `/bulk`/`bulk_menu` — чекбоксы с пагинацией по 10,
    `bulk_toggle`, `bulk_page`, `bulk_all`/`bulk_none`, действия `bulk_do reset_yes|enable|disable|add7|add30|add90|delete`
    (`BulkResetTraffic`, `BulkSetEnable`, `BulkAdjust`, `BulkDelete`), сброс и
    удаление с подтверждением; выбор хранится per-chat и очищается на StopBot.
30. **Fail2ban** (`tgbot_fail2ban.go`): `/bans`/`bans_menu` — список jails и
    IP через `fail2ban-client status [jail]` (парсер `Banned IP list:`),
    `bans_unban_ask/do` с подтверждением, валидация jail/IP, `fail2ban-client set <jail> unbanip <ip>`,
    аудит. `checkFail2banBans` использует тот же парсер, первый запуск только
    заполняет `seenBans` без алертов, новые баны — через `notifyAdmins`;
    планировщик вызывает проверку каждые 5 минут (и health-монитор раз в 6 ч).
31. **Индикаторы:** `sendTyping(chatId)` (`sendChatAction("typing")`) в долгих
    операциях (дашборд, логи, nginx reload, renew cert, ротация, bulk, fail2ban,
    QR/ZIP).
32. **Привязка Android-приложения:** `/pair` (админ) вызывает `CreateControlPairingCode()`
    и присылает одноразовый код на 10 мин; CLI `x-ui control-pair` делает то же
    локально. Подробности control API/relay/APK — `references/android-control.md`.

## Сборка и деплой бота

- Go 1.27.5; сборка статического бинарника:
  ```bash
  CGO_ENABLED=1 GOOS=linux GOARCH=amd64 go build \
    -ldflags "-s -w -extldflags '-static'" -o /tmp/x-ui-patched .
  ```
- Перед деплоем: `go test ./internal/web/service/tgbot/ ./internal/web/job/ ./internal/web/controller/`,
  проверить, что все `I18nBot("...")` ключи есть в `ru-RU.json`/`en-US.json`.
- Деплой на мастер (а для фикса 403 — и на ноды):
  ```bash
  gzip -9 -c /tmp/x-ui-patched | ssh <host> 'cat >/root/x-ui-patched.gz'
  ssh <host> 'gzip -dc /root/x-ui-patched.gz >/root/x-ui-patched && chmod 755 /root/x-ui-patched
    cp -p /usr/local/x-ui/x-ui /root/x-ui-backup-$(date +%Y%m%d-%H%M)
    install -m 755 -o 1001 -g 1001 /root/x-ui-patched /usr/local/x-ui/x-ui
    systemctl restart x-ui && sleep 4 && systemctl is-active x-ui'
  ```
- Проверить: `Telegram bot receiver started`, нет `Failed to localize`/panic/409/401,
  `/etc/x-ui/bot-health.json` валиден, подписка HTTP 200.

## Ограничения и грабли

- Callback data Telegram ≤64 байт: `encodeQuery` хеширует длинные строки в MD5
  (`hashStorage`, TTL 20 мин); старые кнопки через 20 мин вернут `noQuery`. Email с
  пробелами ломает `strings.Split` в callback — имя хранить в `comment`, не в email.
- `SendAnswer`/меню — длинные сообщения режутся `pageMessage` на 2000 символов.
- `bot-health.json` содержит URL подписок (subId) — только root 600.
- Не включать бота на нодах; при смене токена/чата перезапускать бота.
