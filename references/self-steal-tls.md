# Self-steal REALITY, домены и сертификаты

## Почему не сторонний SNI

- `www.microsoft.com:443` не работает в Xray 26.7.28: цепочка сертификатов 8273 байта
  превышает лимит буфера REALITY (`handshake did not complete successfully`).
- `www.apple.com:443` технически работал, но провайдер прислал предупреждение: на
  443 отдаётся TLS-сертификат стороннего домена (типичный признак VPN), это ловит
  ТСПУ; требование — self-steal SNI или малоизвестный домен, иначе порт 443 режут.
- Итог: собственный домен + собственный LE-сертификат + локальный TLS-сайт.

## Выбор домена, проходящего DPI из РФ

Проверка с российского хоста (важен SNI, не DNS):

```bash
out=$(timeout 3 openssl s_client -connect <SERVER_IP>:<SUB_PORT> \
  -servername <TEST_SNI> </dev/null 2>&1)
# быстрый alert "unrecognized name" = ClientHello дошёл (SNI проходит);
# timeout/зависание = SNI заблокирован DPI/провайдером
```

Практические результаты:
- `*.sslip.io`, `*.nip.io`, `*.duckdns.org`, `*.mooo.com`, `*.ddns.net`, `*.hopto.org`
  и подобные wildcard/DDNS SNI — **таймаут** (режутся).
- `*.traefik.me` проходит DPI, но Let's Encrypt возвращает
  `too many certificates (50) already issued for "traefik.me" in last 168h` — не годится.
- `*.backname.io` проходит DPI и позволяет выпустить 90-дневный сертификат.
  Формат: `<IP-через-дефис>.backname.io` (например, `203-0-113-10.backname.io`).
  Это бесплатный публичный сервис, не свой домен; при появлении своего домена лучше
  заменить (A-запись → IP сервера + новый сертификат).
- Обычные домены (`example.com`, `www.google.com` и т.п.) проходят DPI, но не
  принадлежат вам: сертификат на них не выпустить.

## Сертификат и ACME

- Один LE-сертификат на сервер: `/root/cert/selfsteal/fullchain.pem` и `privkey.pem`
  (ключ 600 root). Используется для:
  - nginx-подписки (`<SUB_PORT>`);
  - self-steal target nginx на `127.0.0.1:8444`;
  - Hysteria2 (`tlsSettings.certificateFile/keyFile`).
- Не использовать IP-сертификаты `shortlived` (~6 дней) для подписки/Hysteria2: слишком
  частые перезапуски и риск тихого истечения; удалять старые IP/sslip записи из acme.sh.
- acme.sh v3.1.9, `ec-384`, `--standalone` с HTTP-01:
  ```bash
  acme.sh --issue --standalone -d <SERVER_DOMAIN> --keylength ec-384 \
    --pre-hook 'ufw allow 80/tcp >/dev/null 2>&1 || true' \
    --post-hook 'ufw delete allow 80/tcp >/dev/null 2>&1 || true'
  acme.sh --install-cert -d <SERVER_DOMAIN> --ecc \
    --fullchain-file /root/cert/selfsteal/fullchain.pem \
    --key-file /root/cert/selfsteal/privkey.pem \
    --reloadcmd 'nginx -s reload >/dev/null 2>&1 || true; systemctl reload x-ui >/dev/null 2>&1 || true'
  ```
- Если на сервере установлен nginx с дефолтным сайтом на порту 80, `--standalone` упадёт
  с `tcp port 80 is already used by nginx`: удалить `sites-enabled/default`, остановить
  nginx на время выпуска, затем поднять со своими конфигами (порты 8444 и `<SUB_PORT>`).
- cron: `acme.sh --cron --home /root/.acme.sh >> /var/log/acme-cron.log 2>&1`, в
  `account.conf` `LOG_FILE='/root/.acme.sh/acme.sh.log'`.
- Проверка автопродления: `acme.sh --renew -d <SERVER_DOMAIN> --ecc --force` — должны
  обновиться файлы, пройти `nginx -s reload` + `systemctl reload x-ui` (USR1: только
  Xray), а UFW-правило 80 удалиться.
- `--log`/cron пишут строки `Not a directory, skipping ...` — безобидный шум acme.sh.
- В `acme.sh --list` должен быть только актуальный домен; старые IP/sslip/traefik
  домены удалить (`acme.sh --remove ...` + `rm -rf ~/.acme.sh/<domain>_ecc`).

## nginx: self-steal (8444) и подписка

`/etc/nginx/sites-available/selfsteal.conf`:

```nginx
server {
    listen 127.0.0.1:8444 ssl default_server;
    ssl_reject_handshake on;
}
server {
    listen 127.0.0.1:8444 ssl http2;
    server_name <SERVER_DOMAIN>;
    ssl_certificate     /root/cert/selfsteal/fullchain.pem;
    ssl_certificate_key /root/cert/selfsteal/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_session_cache shared:SelfSteal:1m;
    server_tokens off;
    root /var/www/selfsteal;
    index index.html;
    location / { try_files $uri $uri/ =404; }
}
```

`/etc/nginx/sites-available/nl-vpn-sub.conf`:

```nginx
server {
    listen <SUB_PORT> ssl default_server;
    listen [::]:<SUB_PORT> ssl default_server;
    ssl_reject_handshake on;
}
server {
    listen <SUB_PORT> ssl;
    listen [::]:<SUB_PORT> ssl;
    server_name <SERVER_DOMAIN>;
    ssl_certificate     /root/cert/selfsteal/fullchain.pem;
    ssl_certificate_key /root/cert/selfsteal/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    server_tokens off;
    location ~ ^/<SUB_PATH>/ {
        proxy_pass http://127.0.0.1:2096;
        proxy_http_version 1.1;
        proxy_set_header Host $http_host;
        proxy_set_header X-Forwarded-Host $http_host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header Connection "";
        add_header subscriptions-sort-type ping always;
        add_header autoswitch-on-wifi switch_push always;
        add_header autoswitch-on-wifi-timeout 2 always;
    }
    location / { return 404; }
}
```

- Заглушка `/var/www/selfsteal`: нормальная статическая страница + `robots.txt` +
  `favicon.ico` (не «under construction»).
- `nginx -t && systemctl reload nginx`.

## REALITY serverNames/хост во всех местах

Для каждого REALITY inbound на сервере обновить:
- `streamSettings.realitySettings.serverNames` = `[<SERVER_DOMAIN>]`
- `streamSettings.xhttpSettings.host` = `<SERVER_DOMAIN>` (для XHTTP)
- `streamSettings.realitySettings.settings.serverName` = `<SERVER_DOMAIN>` (поле для
  генерации share-ссылок; его легко забыть!)
- у Hysteria2: `streamSettings.tlsSettings.serverName` = `<SERVER_DOMAIN>` и пути
  сертификатов `/root/cert/selfsteal/...`.
- в мастере outbound'ы балансировщика (`nl-backup`, `nl-backup-ger`):
  `realitySettings.serverName` = домен соответствующей ноды.

## SIGHUP vs USR1 vs restart

- `systemctl reload x-ui` = SIGUSR1 = перезапуск Xray, панель и sub-server не трогает.
- `kill -HUP $(systemctl show -p MainPID --value x-ui)` перезапускает panel + sub-server
  (нужно после смены `subDomain`/`subURI`, чтобы middleware HostValidator перечитал
  новое значение; иначе подписка отдаёт 403).
- `systemctl restart x-ui` — полный перезапуск (кратковременный разрыв VPN), нужен
  после установки нового бинарника.

## Диагностика сертификата

```bash
openssl x509 -in /root/cert/selfsteal/fullchain.pem -noout -subject -issuer -dates
echo | openssl s_client -connect <SERVER_IP>:<SUB_PORT> -servername <SERVER_DOMAIN> 2>/dev/null \
  | openssl x509 -noout -subject -dates
# старый IP-URL должен отклоняться на TLS (ssl_reject_handshake)
```
