# NL VPN Multiserver: скилл для ИИ-агента

Скилл для проектирования, развёртывания, аудита и сопровождения мультисерверной VPN-инфраструктуры на 3x-ui/Xray. Внутри мастер и ноды, единая Happ-подписка, self-steal REALITY, Hysteria2, AmneziaWG 3.1, серверный failover, TLS и ACME, Telegram-бот 3x-ui, control API, Android-приложение, relay-gateway и ручное восстановление мастера.

В репозитории только плейсхолдеры (`<SERVER_IP>`, `<DOMAIN>`, `<UUID>`, `<SUB_ID>`, `<API_TOKEN>` и другие). Реальных IP, паролей, токенов, ключей и ссылок подписок нет.

## Что внутри

- **Telegram-бот 3x-ui:** сводка по всем серверам, health-алерты, управление клиентами, подписка и QR-код.
- **Мастер и ноды:** отдельные ключи, SSH-туннели, node-sync, исправление 403 для API-токена ноды, удаление и обновление нод вместе с Xray и geo-базами.
- **REALITY и TLS:** self-steal на своём домене, выбор SNI, Let's Encrypt через acme.sh, nginx с корректным TLS и проверка DPI.
- **Happ и подписки:** заголовки Happ, RU split, балансировщик, observatory и резервные подписки нод.
- **Control API и Split Control Plane:** привязка устройств по одноразовому коду, ограниченный scope для резервного копирования, локальный агент ноды, relay-gateway, синхронизация устройств и шифрованные резервные копии.
- **Android-приложение:** исходники, сборка APK без Gradle, установка первого сервера с нуля, подбор SNI, уведомления, метрики всех серверов, роли серверов, переименование, смена IP с переконфигурацией, SSH-ключ в приложении, обновление APK через relay и встроенная инструкция.
- **Relay и наблюдаемость:** relay-gateway для control API, relay-watchdog с проверкой мастера, туннеля, резервной копии, сертификата и диска, шифрованная реплика БД мастера.
- **Эксплуатация:** hardening Ubuntu, UFW, fail2ban, BBR, аудит серверов, разбор типовых поломок, ручное переключение мастера и быстрые проверки.

## Установка

```bash
git clone https://github.com/GilGameshx1/nl-vpn-multiserver-skill.git
mkdir -p ~/.agents/skills
ln -sfn "$PWD/nl-vpn-multiserver-skill" ~/.agents/skills/nl-vpn-multiserver
```

Для других агентов скопируйте каталог или сделайте symlink в их каталог навыков (`~/.claude/skills/`, `~/.qwen/skills/` и другие). Структура простая: `SKILL.md` и `references/`. Новый чат подхватит скилл автоматически по описанию.

## Как пользоваться

Обращайтесь к агенту обычными задачами:

- «Проверь все VPN-серверы и логи, нет ли ошибок»: read-only аудит по `references/hardening-ops.md` и `scripts/audit.sh`.
- «Добавь новый сервер как ноду с доменом ...»: `references/3x-ui-nodes.md` и `references/self-steal-tls.md`.
- «Почему с российского хоста не работает Reality или подписка»: `references/troubleshooting.md`, сначала проверить SNI и DPI.
- «Настрой или почини Telegram-бота 3x-ui»: `references/telegram-bot.md`.
- «Настрой Happ-подписку, split RU и не-RU, failover»: `references/architecture.md` и `references/xray-failover.md`.
- «Разберись с Android-приложением и control API»: `references/android-control.md`.
- «Мастер упал, подними из резервной копии или перенеси на новый VPS»: `references/master-failover.md` и `scripts/nlvpnbk-decrypt.py`.

Перед работой на серверах агент собирает факты без изменений, сверяет их с инвариантами из `SKILL.md`, делает резервную копию изменяемых файлов и БД, а после изменений проверяет сервисы, подписку и протоколы реальным клиентом.

## Структура

```text
SKILL.md                       инварианты, сценарии, быстрые проверки
references/architecture.md     архитектура, порты, протоколы, Happ, RU split
references/self-steal-tls.md   DPI и SNI, backname и ACME, nginx, сертификаты
references/3x-ui-nodes.md      панель, ноды, туннели, node-sync, AWG
references/xray-failover.md    outbounds, balancer, observatory, ссылки и тесты
references/telegram-bot.md     доработки бота, health-монитор, сборка
references/hardening-ops.md    hardening Ubuntu, аудит, что норма в логах
references/troubleshooting.md  симптом, причина, исправление
references/android-control.md  control API, Split Control Plane, Android, relay
references/master-failover.md  ручное восстановление и переключение мастера
references/android-changelog.md история версий Android и Control API
templates/                     nginx, systemd, hardening drop-in, health JSON
scripts/                       xui_api.py, audit.sh, check_no_secrets.sh, nlvpnbk-decrypt.py
```

## Безопасность

- Не коммитить IP, домены, пароли, токены, ключи и ссылки подписок.
- Перед коммитом запускать `bash scripts/check_no_secrets.sh`.
- Резервные копии БД содержат TOTP, API-токены и ключи клиентов. Хранить их только в зашифрованном виде и вне git.
