# Архитектура и подписка

## Схема

```
                 Happ / клиенты
        ┌──────────────┼──────────────┐
        │              │              │
   <MASTER_IP>     <NODE1_IP>     <NODE2_IP> ...
   master (3x-ui)   node 1 (3x-ui)  node 2 (3x-ui)
   панель loopback  панель loopback панель loopback
   4 inbound'а      4 inbound'а     4 inbound'а
        │              ▲              ▲
   Xray balancer       │ SSH tunnel   │ SSH tunnel
   nl-main / nl-backup┴──────────────┘  (с мастера, loopback)
```

- Мастер: панель + локальные inbound'ы + серверный failover-балансировщик + Telegram-бот +
  HTTPS-подписка. Ноды: свои inbound'ы, панель только на loopback, HTTPS-подписка.
- Один клиент (email/uuid/subId/auth) привязан ко всем inbound'ам. У каждого сервера
  уникальные REALITY/AWG server-ключи, XHTTP path, shortId, salamander password.
- Подписка мастера отдаёт ссылки всех серверов; у каждой ноды есть отдельная резервная
  подписка (тот же `subId`, только её inbound'ы).

## Протоколы на каждом сервере

| # | Inbound | Порт | Параметры |
|---|---|---|---|
| 1 | VLESS + XHTTP + REALITY | TCP 443 | `mode=stream-one`, `flow` пустой, `fp=firefox`, target `127.0.0.1:8444`, SNI/host `<SERVER_DOMAIN>` |
| 2 | VLESS + TCP + REALITY + Vision | TCP 8443 | `flow=xtls-rprx-vision`, `fp=firefox`, target `127.0.0.1:8444`, SNI `<SERVER_DOMAIN>` |
| 3 | Hysteria2 | UDP 8443 | `version=2`, `obfs=salamander`, ALPN `h3`, `sni=<SERVER_DOMAIN>`, сертификат `/root/cert/selfsteal/{fullchain,privkey}.pem` |
| 4 | AmneziaWG 3.1 | UDP 51820 | userspace `amneziawg-go` внутри x-ui; MTU 1280, 3.1-obfuscation, `I1=<...>`, server keys уникальны |

- Xray inbound'ы слушают `0.0.0.0`/`*`, но UFW пускает только нужные порты.
- Hysteria2 и Vision делят номер 8443 (UDP и TCP).
- AWG слушает UDP 51820 и поднимает embedded-интерфейс; SOCKS-мост x-ui слушает только
  `127.0.0.1`.
- У каждого сервера свой домен `<ip-with-dashes>.<domain>` для self-steal SNI и
  подписки; в ссылках адрес — IP, SNI/host — домен.

## Подписка и Happ

- 3x-ui sub-server: `127.0.0.1:2096`, настройки в БД `settings`: `subEnable`, `subPort`,
  `subPath`, `subDomain`, `subURI`, `subEncrypt`, `subJsonEnable`, `subEnableRouting`,
  `subHideSettings`, `subUpdates`, `subTitle`, `subRoutingRules`.
- Снаружи nginx HTTPS на `<SUB_PORT>` проксирует на `127.0.0.1:2096`; `Host` пробрасывается
  как `$http_host`; server block имеет `server_name <SERVER_DOMAIN>` и отдельный
  default server с `ssl_reject_handshake on`.
- Заголовки Happ (обязательны):
  ```
  subscriptions-sort-type: ping
  autoswitch-on-wifi: switch_push
  autoswitch-on-wifi-timeout: 2
  ```
- 3x-ui дополнительно отдаёт `Routing-Enable: true`, `Routing: happ://routing/onadd/...`,
  `Hide-Settings: 1`, `Subscription-Userinfo`, `Profile-Update-Interval`, `Profile-Title`.
- Профиль RU/не-RU (`GlobalProxy=true`): напрямую `geosite:category-ru`,
  `geosite:private`, `geoip:ru`, `geoip:private`; остальное — через VPN.
  `geosite:geolocation-ru` в `geosite.dat` отсутствует — не использовать.
- `subEncrypt=true` (base64), `subJsonEnable=false`: JSON-подписка в этой сборке даёт
  невалидный вывод для AmneziaWG; путь JSON в nginx allowlist не держать.
- `subURI` = `https://<SERVER_DOMAIN>:<SUB_PORT>/<SUB_PATH>/`; после изменения
  `subDomain`/`subURI` нужен SIGHUP or restart sub-server (см. `3x-ui-nodes.md`).
- `subId` одинаковый на всех серверах; ссылка на резервную подписку:
  `https://<NODE_DOMAIN>:<NODE_SUB_PORT>/<NODE_SUB_PATH>/<SUB_ID>`.

## Happ: важные ограничения

- `autoswitch-on-wifi` выбирает первый сервер по сохранённому порядку, не проверяя ping;
  `subscriptions-sort-type: ping` влияет только на отображение.
- Поэтому при отказе мастера/egress нужен серверный failover (`xray-failover.md`), а при
  полном отказе мастера — вручную выбрать `SERV100-*`/`SERVGER-*` или резервную подписку.
- Имена inbound'ов начинаются с префиксов сервера (`SERV1-`, `SERV100-`, `SERVGER-`).

## Роли серверов и порты

| Роль | Открытые порты (UFW) | Подписка |
|---|---|---|
| master | 22/tcp, 443/tcp, 8443/tcp+udp, 51820/udp, `<SUB_PORT>/tcp` | свой `<SUB_PORT>` |
| node | то же + свой `<NODE_SUB_PORT>/tcp` | свой `<NODE_SUB_PORT>` |

Порт 80/tcp закрыт постоянно; открывается только pre-hook'ом ACME на время HTTP-01 и
удаляется post-hook'ом.
