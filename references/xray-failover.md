# Xray: failover, линки, Happ routing

## Inbound'ы и share-поля

- `stream_settings.realitySettings`:
  - `target`: `127.0.0.1:8444` (self-steal target);
  - `serverNames`: `["<SERVER_DOMAIN>"]`;
  - `privateKey` (base64url), `shortIds` (hex), `settings.publicKey` = публичный ключ
    из `xray x25519 -i <privateKey>` (строка `Password`), `settings.serverName` =
    `<SERVER_DOMAIN>`, `settings.fingerprint` = `firefox`, `spiderX` = `/`.
- XHTTP: `xhttpSettings`: `path` случайный `/...`, `host` = `<SERVER_DOMAIN>`,
  `mode` = `stream-one`, padding/sc* как в шаблоне.
- Vision: `network=tcp`, `tcpSettings.header.type=none`, `flow=xtls-rprx-vision` у
  клиента в `settings.clients`.
- Hysteria2: `settings.version=2`, `streamSettings.network=hysteria`,
  `hysteriaSettings.version=2`, `tlsSettings.serverName=<SERVER_DOMAIN>`, `alpn:["h3"]`,
  `certificates` = `/root/cert/selfsteal/...`, `finalmask.udp:[{type:"salamander",
  settings:{password:"<OBFS_PASSWORD>"}}]`.
- AmneziaWG: `protocol=amneziawg`, `port=51820`; в `settings.clients[]` клиентские
  `email/subId/privateKey/publicKey` (client keys), в `settings.server` — уникальные
  server `privateKey/publicKey/headerProtectionKey`, `subnetIp`, `subnetCidr`, `mtu:1280`,
  `jc/jmin/jmax`, `s1..s4`, `h1..h4`, таймеры, `i1`, `randomTrailers`,
  `disableCookies`, DNS.
- Share-поля в master mirror: `share_addr_strategy=custom`, `share_addr=<IP сервера>`;
  иначе подписка выдаст `127.0.0.1`.

## Серверный failover на мастере

- `outbounds`:
  - `nl-main` — `freedom`, `settings.domainStrategy=UseIP` (выход через мастер);
  - `nl-backup` — VLESS TCP+REALITY+Vision на `<NODE1_IP>:8443`, UUID клиента,
    `flow=xtls-rprx-vision`, SNI `<NODE1_DOMAIN>`, `publicKey`/`shortId` от Vision
    inbound'а ноды, `fingerprint=firefox`, `spiderX=/`;
  - `nl-backup-ger` (и аналоги) — такой же на каждую дополнительную ноду.
- `routing.rules`:
  - inbound `api` → outbound `api`;
  - `ip: geoip:private` → `blocked`;
  - `protocol: bittorrent` → `blocked`;
  - `network: tcp,udp` → `balancerTag: nl-balancer`.
- `routing.balancers`: `[{tag:"nl-balancer", selector:["nl-"], strategy:{type:"leastPing"},
  fallbackTag:"nl-main"}]`.
- `burstObservatory`: `subjectSelector:["nl-"]`, `pingConfig`:
  `destination: https://connectivitycheck.gstatic.com/generate_204`,
  `interval: 30s`, `sampling: 6`, `timeout: 5s`, `httpMethod: HEAD`.
- При добавлении ноды добавить её Vision-outbound с префиксом `nl-` (чтобы попал в
  selector); иначе она будет только отдельной ссылкой в подписке.
- Проверка override:
  ```bash
  POST panel/api/xray/balancerOverride  tag=nl-balancer target=nl-backup-ger
  # Xray-клиент через master XHTTP -> api.ipify.org должен вернуть <NODE_IP>
  POST panel/api/xray/balancerOverride  tag=nl-balancer target=
  ```
- `observatory/burst ... nl-main: io: read/write on closed pipe` — шум probe; при
  желании заменить probe на GET/другой URL, но на доступность не влияет.

## Проверка протоколов клиентом

- Не ограничиваться проверкой подписки (`curl` 200): собирать локальный Xray-конфиг
  (socks inbound + outbound из параметров ссылки) и проверять `curl --socks5-hostname
  127.0.0.1:<port> https://api.ipify.org` → ожидаемый внешний IP сервера.
- Для каждого сервера проверять XHTTP Reality, Vision, Hysteria2; для Hysteria2
  outbound в Xray: `protocol:"hysteria"`, `settings:{version:2,address:<IP>,port:8443}`,
  `streamSettings:{network:"hysteria",security:"tls",hysteriaSettings:{version:2,auth},
  tlsSettings:{serverName:<DOMAIN>,alpn:["h3"],fingerprint:"firefox"},
  finalmask:{udp:[{type:"salamander",settings:{password}}]}}`.
- Проверять с российского хоста **напрямую** (без SSH-туннеля): DPI может резать
  конкретный SNI, даже если с NL-сервера всё работает.
- AmneziaWG: проверять, что UDP 51820 слушается и x-ui запускает embedded interface;
  полноценный handshake требует клиента AmneziaWG.

## Happ-подписка

- Заголовки и профиль — см. `architecture.md`.
- `subDomain`/`subURI` должны совпадать с публичным доменом/портом; после смены —
  SIGHUP/restart x-ui (иначе 403 от `DomainValidatorMiddleware`).
- Nginx `proxy_set_header Host $http_host;` обязателен: sub-server валидирует Host.
- JSON-подписка: `subJsonEnable=false` (невалидный вывод для AmneziaWG); nginx location
  только для основного `<SUB_PATH>`.
- QR/ссылки: при выдаче клиенту по умолчанию отдавать только основную подписку;
  все отдельные ссылки/QR — по отдельной кнопке/ZIP.
- Внутренний fetch подписки ботом/скриптами — через `http://127.0.0.1:2096` с
  `Host: <SUB_DOMAIN>` (не зависит от nginx/сертификата).
