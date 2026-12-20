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
`tgbot_extras.go`), `internal/web/translation/*.json`.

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

## Сборка и деплой бота

- Go 1.27.5; сборка статического бинарника:
  ```bash
  CGO_ENABLED=1 GOOS=linux GOARCH=amd64 go build \
    -ldflags "-s -w -extldflags '-static'" -o /tmp/x-ui-patched .
  ```
- Перед деплоем: `go test ./internal/web/service/tgbot/ ./internal/web/controller/`,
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
