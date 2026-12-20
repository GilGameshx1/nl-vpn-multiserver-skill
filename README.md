# NL VPN Multiserver — скилл для ИИ-агента

Скилл для проектирования, развёртывания, аудита и сопровождения мультисерверной
VPN-инфраструктуры на 3x-ui/Xray: мастер + ноды, единая Happ-подписка, self-steal
REALITY, Hysteria2, AmneziaWG 3.1, серверный failover, TLS/ACME и Telegram-бот 3x-ui.

В репозитории только плейсхолдеры (`<SERVER_IP>`, `<DOMAIN>`, `<UUID>`, `<SUB_ID>`,
`<API_TOKEN>` и т.п.) — реальных IP, паролей, токенов, ключей и ссылок нет.

- **Telegram-бот 3x-ui** — сводка «Состояние сервера» по всем серверам, health-алерты,
  управление клиентами (имя, удаление, подключения, основная подписка и QR).
  
## Установка

```bash
git clone https://github.com/GilGameshx1/nl-vpn-multiserver-skill.git
mkdir -p ~/.agents/skills
ln -sfn "$PWD/nl-vpn-multiserver-skill" ~/.agents/skills/nl-vpn-multiserver
```

Для других агентов — скопировать/симлинкнуть каталог в их каталог навыков
(`~/.claude/skills/`, `~/.qwen/skills/` и т.д.); структура `SKILL.md` + `references/`.
Новый чат/сессия подхватит скилл автоматически по `description`.

## Как пользоваться

Обращаться к агенту обычными задачами:

- «Проверь все VPN-серверы и логи, нет ли ошибок» → read-only аудит по
  `references/hardening-ops.md` и `scripts/audit.sh`.
- «Добавь новый сервер как ноду с доменом …» → `references/3x-ui-nodes.md` +
  `references/self-steal-tls.md`.
- «Почему с российского хоста не работает Reality/подписка» →
  `references/troubleshooting.md` (первым делом проверить SNI/DPI).
- «Настрой/почини Telegram-бота 3x-ui» → `references/telegram-bot.md`.
- «Настрой Happ-подписку, split RU/не-RU, failover» → `references/architecture.md`,
  `references/xray-failover.md`.

Перед выполнением на серверах агент должен: собрать факты read-only, сверить с
инвариантами из `SKILL.md`, сделать бэкап изменяемых файлов/БД, после изменений
проверить сервисы/подписку/протоколы реальным клиентом.

## Структура

```
SKILL.md                       инварианты, сценарии, быстрые проверки
references/architecture.md     архитектура, порты, протоколы, Happ, RU split
references/self-steal-tls.md   DPI/SNI, backname/ACME, nginx, сертификаты
references/3x-ui-nodes.md      панель, ноды, туннели, node-sync, 403-фикс, AWG
references/xray-failover.md    outbounds/balancer/observatory, линки, тесты
references/telegram-bot.md     все доработки бота, health-монитор, сборка
references/hardening-ops.md    hardening Ubuntu, аудит, что норма в логах
references/troubleshooting.md  симптом → причина → исправление
templates/                     nginx, systemd, hardening drop-in, health JSON
scripts/                       xui_api.py, audit.sh, check_no_secrets.sh
```

## Безопасность

- В репозиторий не коммитить IP/домены/пароли/токены/ключи/ссылки подписок.
- Перед коммитом: `bash scripts/check_no_secrets.sh`.
- Бэкапы БД содержат TOTP/API-токены/ключи клиентов — только шифрованно и вне git.
