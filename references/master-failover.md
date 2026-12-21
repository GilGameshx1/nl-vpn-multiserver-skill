# Ручное переключение и восстановление мастера

Автоматического leader failover и горячего standby в инфраструктуре нет. Этот документ описывает ручной сценарий: что продолжает работать при падении мастера, как поднять его обратно из шифрованного бэкапа на relay и как перенести мастер на другой сервер.

## Что работает без мастера

- Ноды продолжают обслуживать VPN-трафик: Xray, Hysteria2, AmneziaWG и их резервные подписки не зависят от мастера.
- Клиенты Happ продолжают подключаться по уже загруженному профилю и резервным подпискам нод.
- Control API нод доступен в локальном режиме (`/api/v1/local/*`), если мастер недоступен, а устройство уже кэшировало токен на ноде.
- Relay-gateway остаётся точкой входа для приложения, но пока мастер за туннелем не отвечает, управление мастером и его подпиской недоступно. Relay-watchdog пришлёт алерт в Telegram.
- Telegram-бот и health-мониторинг мастера на время недоступности мастера не работают.

## Что подготовить заранее

- Свой домен с управляемой DNS-записью A/AAAA. Домены вида `<IP-через-дефис>.backname.io` привязаны к IP: при переносе мастера на другой IP придётся менять домен и SNI в inbound'ах и перевыпускать клиентские ссылки. Свой домен позволяет оставить тот же адрес и переключить только DNS.
- Пароль шифрованного бэкапа в менеджере паролей (на relay он лежит в `/etc/nl-relay/backup-password`, но при потере relay нужен отдельный экземпляр).
- Копия конфигурации мастера вне мастера: `/root/.ssh` (ключи SSH-туннелей к нодам и relay), `/etc/systemd/system/node-tunnel*.service`, `/etc/x-ui/control-api.json`, `/etc/x-ui/bot-health.json`, `/etc/x-ui/control-devices.json`, конфиги nginx и `/root/cert`. В ежедневный `NLVPNBK1`-бэкап входит только база `/etc/x-ui/x-ui.db`, остальные файлы нужно сохранить отдельно в зашифрованном виде.
- Доступ к VPS мастера, relay и нод, а также к DNS-панели домена.

## Сценарий 1. Мастер жив, но база повреждена или нужен откат

1. Скачайте последний файл `master-*.nlvpnbk` с relay из `/var/backups/nl-vpn/` (права 600).
2. Если Control API мастера отвечает, восстановите бэкап из приложения: «Бэкапы → Восстановить из бэкапа» или через API `POST /api/v1/backup/restore` с паролем и base64 файла. Сервер сам создаст `/root/x-ui-backup-before-restore-*` и перезапустит x-ui.
3. Если Control API не отвечает, расшифруйте файл на мастере офлайн:
   ```bash
   python3 scripts/nlvpnbk-decrypt.py master-YYYYMMDD-HHMMSS.nlvpnbk /root/nl-restore.db
   systemctl stop x-ui
   cp -a /etc/x-ui/x-ui.db /root/x-ui-backup-manual-$(date +%s)
   install -m 600 /root/nl-restore.db /etc/x-ui/x-ui.db
   rm -f /etc/x-ui/x-ui.db-wal /etc/x-ui/x-ui.db-shm
   systemctl start x-ui
   curl -fsS http://127.0.0.1:21600/api/v1/health
   ```
4. Проверьте сервисы, подписку, health-цели, устройства и health relay через публичный HTTPS.

## Сценарий 2. Мастер недоступен или переносится на другой VPS

1. Не удаляйте старый диск/VPS, пока не восстановите доступ и не убедитесь, что ноды работают.
2. Поднимите новый VPS на Ubuntu 22.04/24.04 x86_64: базовые пакеты, UFW, fail2ban, BBR/fq, journald, SSH hardening, та же версия пропатченного x-ui (с control API, ботом, provisioning и локальным агентом) и Xray/geo-базы в `/usr/local/x-ui/bin`.
3. Если используется свой домен, переключите A/AAAA-запись на новый IP заранее. Если домен привязан к IP (backname.io), новым доменом станет `<NEW_IP_DASHED>.backname.io`; после восстановления БД нужно будет обновить домен и SNI во всех inbound'ах, подписке и nginx, а клиентам выдать новые ссылки.
4. Остановите x-ui на новом VPS, расшифруйте последний `master-*.nlvpnbk` с relay в `/etc/x-ui/x-ui.db` (права 600), удалите `-wal/-shm` и запустите x-ui.
5. Восстановите конфигурацию вне БД: `/etc/x-ui/control-api.json`, `/etc/x-ui/bot-health.json`, `/etc/x-ui/control-devices.json`, ключи `/root/.ssh`, systemd-юниты туннелей к нодам. Если ключей нет, создайте новые ключи мастера, добавьте их в `authorized_keys` нод с ограничением `permitopen` и пересоздайте туннели.
6. Выпустите сертификат Let's Encrypt для домена мастера, настройте nginx (self-steal, HTTPS-подписка, скрытый control path), проверьте UFW и порты.
7. На relay обновите `master-tunnel.service`: адрес нового мастера и ключ. На новом мастере добавьте публичный ключ relay в `/root/.ssh/authorized_keys` с ограничением `restrict,port-forwarding,permitopen="127.0.0.1:21600"`. Перезапустите `master-tunnel` и проверьте:
   ```bash
   systemctl restart master-tunnel
   curl -fsS http://127.0.0.1:21601/api/v1/health
   python3 /usr/local/sbin/nl-relay-watchdog.py --dry-run
   ```
   Публичный URL relay и путь control API остаются прежними, поэтому приложение и relay-backup продолжат работать без смены endpoint'ов.
8. Проверьте на новом мастере: `x-ui` active, все ноды online, устройство `Honor` и `relay-backup` на месте, `POST /api/v1/backup/encrypted` с токеном relay проходит (scope `backup`), подписка отдаёт все ссылки, Telegram-бот запущен только на мастере.
9. После стабилизации обновите резервную копию конфигурации вне мастера и при необходимости повторите тестовый restore на отдельном стенде.

## Проверка после переключения

```bash
# на мастере
systemctl is-active x-ui nginx fail2ban
curl -fsS http://127.0.0.1:21600/api/v1/health
curl -sS -o /dev/null -w '%{http_code}\n' -A 'Happ/1.0' 'https://<DOMAIN>:<SUB_PORT>/<SUB_PATH>/<SUB_ID>'
# на relay
systemctl is-active nginx master-tunnel fail2ban nl-relay-watchdog.timer
curl -fsS http://127.0.0.1:21601/api/v1/health
ls -lh /var/backups/nl-vpn/ | tail
```

## Ограничения

- Переключение мастера занимает время и требует ручных действий; DNS-кеш и клиенты могут какое-то время видеть старый IP.
- Без своего домена смена IP мастера означает смену домена и SNI, поэтому старые клиентские ссылки нужно перевыпустить.
- Relay-watchdog проверяет мастера и relay, но не заменяет внешний мониторинг доступности самих нод.
