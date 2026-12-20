# Диагностика: симптом → причина → исправление

| Симптом | Причина | Исправление |
|---|---|---|
| С RU-хоста TLS/Reality к серверу зависает (timeout), с NL работает | DPI режет SNI (`*.sslip.io`, `*.nip.io`, `*.duckdns.org`, DDNS) | Сменить домен/SNI на проходящий DPI (например `<ip-dashes>.backname.io`), перевыпустить серт, обновить serverNames/xhttp.host/settings.serverName/subDomain/Hysteria SNI/outbound SNI, подписку и Happ |
| Провайдер угрожает закрыть 443: сторонний сертификат | REALITY target `www.apple.com`/CDN | Перейти на self-steal: свой домен + LE-серт + `target=127.0.0.1:8444` + nginx `ssl_reject_handshake`, затем «Перепроверить» у провайдера |
| REALITY не поднимается с `www.microsoft.com` | Цепочка сертификатов 8273 байта > буфер REALITY | Не использовать; self-steal |
| `acme.sh --issue` → `tcp port 80 is already used by nginx` | Установлен дефолтный nginx-сайт на 80 | `systemctl stop nginx`, удалить `sites-enabled/default`, выпустить серт, поднять свои конфиги (8444 + `<SUB_PORT>`) |
| LE `rateLimited ... 50 ... in last 168h` на `traefik.me` | Общая зона/лимит LE | Использовать домен без rate-limit (например `backname.io`) или свой домен |
| Подписка HTTPS отдаёт 403 после смены `subDomain`/`subURI` | Sub-server не перечитал настройки; `DomainValidatorMiddleware` сравнивает Host | `kill -HUP $(systemctl show -p MainPID --value x-ui)` (SIGHUP перезапускает panel+sub), не путать с `systemctl reload x-ui` (USR1 = только Xray) |
| В логе `remote <node> activeInbounds: HTTP 403` каждые 5 сек | В `nodeSyncScopeAllow` нет `/clients/activeInbounds` | Добавить маршрут в `api.go` + тест, пересобрать панель, выкатить на ноду (и мастер) |
| В подписке ссылки ноды ведут на `127.0.0.1` | У master mirror `share_addr_strategy=node`/пусто | Выставить `custom` + IP ноды (API `inbounds/update`; для AWG — SQLite, см. `3x-ui-nodes.md`) |
| Обновление AWG-inbound'а ноды: `amneziawg inbounds cannot be assigned to a node` | AWG не в `nodeEligibleProtocols` | Менять `share_addr_strategy/share_addr` напрямую в SQLite мастера |
| Нода offline/desync после reboot | Не поднялся SSH-туннель или панель ноды | Проверить `systemctl status node-tunnel-*`, `ss -lntp | grep <LOCAL_TUNNEL_PORT>`, ключ/`permitopen`, `systemctl status x-ui` на ноде |
| `observatory/burst ... read/write on closed pipe` | Особенность probe HEAD/keep-alive | Не влияет на failover; можно сменить probe URL/метод |
| `node traffic sync ... context deadline exceeded` | Кратковременный сбой SSH-туннеля/сети | Проверить heartbeat/ноды; при учащении — таймауты/туннель; не путать с отказом |
| Ноды/подписки обслуживаются, но Happ не обновляет/старые ссылки | Старые SNI/URL; Happ кэширует подписку | Обновить/переимпортировать подписку в Happ после смены домена/портов; проверить `cache-control`/URL |
| Hysteria2 не подключается после смены сертификата | Xray загрузил старый серт при старте | Проверить hook ACME `systemctl reload x-ui` (USR1) и `sni` в ссылке; при необходимости `systemctl restart x-ui` |
| Telegram-бот молчит/409 Conflict | Второй polling (бот включён на ноде) или неверный токен | Оставить `tgBotEnable=true` только на мастере, перезапустить x-ui; при 409 — остановить второй экземпляр/перевыпустить токен |
| Бот после обновления пишет ошибки локализации/пустые сообщения | В `translation/*.json` нет нового ключа (`I18nBot` возвращает `""`) | Добавить ключ во все `translation/*.json`, пересобрать бинарник, проверить `Failed to localize` в логе |
| Бот при добавлении шлёт кучу QR/ссылок | Старая логика `submit` вызывала `sendClientIndividualLinks` + `sendClientQRLinks` | После создания клиента вызывать только `sendClientSubLinks`; QR-кнопка — только основной QR + ссылка |
| «Состояние сервера» показывает только мастер | `getServerUsage` использовал локальный `prepareServerUsageInfo()` | Вызывать единую сводку `buildNodesDashboardText()` (мастер + DNS/TLS/подписки/ноды), клавиатура `nodesDashboardKeyboard()` |
| Кнопка «Все клиенты» просит выбрать inbound | Кнопка вела на `get_inbounds` | Вести на список клиентов (`clients_list`), отображать имена (`comment`) с fallback email |
| Callback-кнопка «noQuery» | Длинный callback >64 байт, hashStorage TTL 20 мин истёк | Использовать короткие callback/ID или увеличить TTL; не кликать старые кнопки |
| В `bot-health.json` проблема/алерты не приходят | Нет файла/невалидный JSON или бот не запущен | Проверить `/etc/x-ui/bot-health.json` (root 600), `Telegram bot receiver started`, логи; health-монитор стартует через 30 с и каждые 6 ч |
| Клиент удалён/изменён в панели, но нода/подписка не обновилась | Нода offline/desync или нужно принудительное обновление | Проверить `nodes` status, `node-tunnel-*`, повторный sync; `x-ui` на ноде и лог |
| `ufw.log` не пишется | `/var/log` 755 root:syslog, rsyslog не может создать файл | Создать `/var/log/ufw.log` `syslog:adm 640`, перезапустить rsyslog |
| Kernel `soft lockup` / `rcu stall` на 1 vCPU | Тяжёлый unattended-upgrade/нагрузка/хост-сосед | Обновляться в окне, nice/ionice, reboot, мониторить dmesg; при повторе — тикет провайдеру |
| Старый IP/URL подписки перестал работать | Nginx default server `ssl_reject_handshake on` + смена домена | Это ожидаемо; выдать новый URL подписки/Happ; старые пути не проксируются |
| Ссылки/QR в боте не строятся при проблеме nginx | Бот раньше ходил на публичный HTTPS | Использовать локальный fetch `http://127.0.0.1:2096/<subPath>/<subId>` с `Host: <subDomain>` |
| Секреты в репозитории/чате | Случайно выгружены БД/креды | Немедленно ротировать токены/пароли/ключи/UUID, почистить историю; в скилле только плейсхолдеры и `scripts/check_no_secrets.sh` |
