# Control API и Android-приложение

## Архитектура

- В пропатченный x-ui встроен локальный HTTP control API (`internal/web/service/tgbot/tgbot_control.go`,
  запуск/остановка из `main.go`: `StartControlAPI()` / `StopControlAPI()`). Слушает `127.0.0.1:21600`.
- Наружу публикуется существующим nginx на порту подписки через скрытый prefix-location:
  ```nginx
  location ^~ /<CONTROL_PATH>/ {
      proxy_pass http://127.0.0.1:21600/;
      proxy_http_version 1.1;
      proxy_set_header Host $http_host;
      proxy_set_header X-Forwarded-Proto https;
      proxy_set_header X-Real-IP $remote_addr;
      proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
      proxy_set_header Connection "";
      proxy_read_timeout 65s;
      proxy_send_timeout 65s;
      client_max_body_size 2m;
  }
  ```
  Новые порты/сертификаты не требуются — используется существующий LE-сертификат и TLS-порт.
- Конфиг на каждом сервере: `/etc/x-ui/control-api.json` (chmod 600):
  ```json
  {
    "enabled": true,
    "listen": "127.0.0.1:21600",
    "name": "<SERVER_NAME>",
    "role": "master",
    "relay_url": ""
  }
  ```
  На ноде: `role: "node"`, `relay_url: "http://127.0.0.1:21601"`.
- **Relay через ноды:** в systemd-туннелях на мастере (`node-tunnel*.service`) к `ssh` добавляется
  `-R 127.0.0.1:21601:127.0.0.1:21600`; тогда на ноде `127.0.0.1:21601` ведёт к control API мастера
  через SSH-туннель. Нода обрабатывает локально только `GET /api/v1/health` (добавляет
  `master_reachable`), остальные `/api/v1/*` проксирует на мастер. Если IP мастера заблокирован
  у клиента, приложение подключается к ноде и работает через relay. `authorized_keys` туннельного
  ключа с `restrict,port-forwarding,permitopen=...` разрешает такой remote-forward (проверено).
- Агент на ноде не проверяет токен — он проксирует `Authorization` на мастер, где идёт проверка.

## Авторизация

- Одноразовый код привязки: команда бота `/pair` (админ) или CLI `x-ui control-pair`.
  Код (8 символов, TTL 10 мин) хранится в `/etc/x-ui/control-pairing.json` (600), удаляется при использовании.
- `POST /api/v1/pair` `{code, device_name}` → `{token, device_id, ...}`; токен случайный 32 байта,
  в `/etc/x-ui/control-devices.json` (600) хранится только SHA-256 (`token_hash`), имя, даты, `revoked`.
- Все `/api/v1/*` кроме `/health` и `/pair` требуют `Authorization: Bearer <token>`.
  Есть rate-limit на попытки pairing (10 за 10 мин на IP).
- Отзыв: `GET /api/v1/devices`, `DELETE /api/v1/devices/{id}`, `POST /api/v1/pair-code` (новый код).
- Аудит: `/var/log/x-ui/tgbot-audit.log` строки `api device=<name>(<id>) action...`.

## API (v1)

- `GET /health` — публичный `{ok, role, name, hostname, version, time, master_reachable?}`.
- `GET /overview` — мастер (Xray, CPU, RAM, disk, load, online), targets (DNS/TLS/подписка),
  nodes (status/latency/CPU/RAM/heartbeat/error), `clients_count`, `bans_count`, `bot_settings`.
- `GET /clients`, `GET /clients/{email}` (включая `subscription_url`, `json_url`, `links`, `inbound_ids`).
- `POST /clients` `{email,name,total_bytes,expiry_time,limit_ip,tg_id,sub_id?,enable?,inbound_ids}`.
- `PATCH /clients/{email}` `{name?,enable?,total_bytes?,expiry_time?,limit_ip?,tg_id?}`.
- `DELETE /clients/{email}`.
- `POST /clients/{email}/reset-traffic|rotate-subid|rotate-uuid`.
- `POST /clients/{email}/presets` `{traffic_gb?,add_days?,reset_traffic?}`.
- `POST /clients/{email}/inbounds` `{inbound_ids}` (attach недостающих / detach лишних).
- `POST /clients/bulk` `{emails, action: reset|enable|disable|add7|add30|add90|delete}`.
- `GET /inbounds` — список inbound'ов.
- `POST /actions/restart-xray` `{node_id}` (`0` = мастер), `/actions/reload-nginx`,
  `/actions/reload-sub` (SIGHUP, асинхронно), `/actions/renew-cert` (acme.sh --renew --force,
  асинхронно, кулдаун 30 мин).
- `GET /logs?type=xui|nginx|acme&lines=...`.
- `GET /bans`, `POST /bans/unban` `{jail, ip}` (валидация IP и имени jail).
- `GET /settings`, `PATCH /settings` — тот же `botConfig` (timezone/quiet hours/digest/dashboard).
- `GET /devices`, `DELETE /devices/{id}`, `POST /pair-code`.
- `GET /backup` — бинарный `x-ui.db` (содержит секреты, только по админ-токену).

## Android-приложение

- Нативная оболочка WebView + Java-мост (`AndroidBridge`) без AndroidX/Gradle-зависимостей:
  UI — один `assets/www/index.html` (+ офлайн `qrcode.min.js`), сеть — `HttpURLConnection` в Java,
  HTTPS-only. Токен шифруется AES-GCM ключом в Android Keystore и хранится в SharedPreferences.
- Сборка без Gradle: JDK 17 + Android SDK `platforms;android-35` + `build-tools;35.0.0`:
  `javac -source 8 -target 8 -bootclasspath android.jar`, `d8 --release --min-api 26`,
  `aapt2 link -A assets`, добавить `classes.dex`, `zipalign`, `apksigner sign` (v2/v3).
  Ключ подписи хранить отдельно (chmod 600); без него обновления APK не установятся поверх.
- Возможности: выбор доступного endpoint'а (master или ноды-relay), обзор/серверы/ноды,
  действия мастера, клиенты (CRUD, пресеты, сброс, ротация subId/UUID, inbounds, bulk),
  подписка/QR, fail2ban, логи, настройки бота, устройства/pairing, сохранение бэкапа БД.
- Ограничения: APK не проверялся на реальном устройстве, если оно не подключено по adb;
  при блокировке всех IP серверов нужен отдельный relay/clean endpoint.
