# Hardening и эксплуатация Ubuntu-серверов

Цель: одинаковый, проверяемый базовый уровень для мастера и всех нод.

## Обновления и reboot

```bash
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
apt-get update
apt-get -y -o Dpkg::Options::="--force-confdef" -o Dpkg::Options::="--force-confold" upgrade
apt-get -y -o Dpkg::Options::="--force-confdef" -o Dpkg::Options::="--force-confold" dist-upgrade
apt-get -y autoremove && apt-get clean
dpkg --audit
# reboot в новое ядро (6.8.0-155+); проверить uname -r
```
- Автоматические обновления Ubuntu должны быть ограничены по CPU и IO: drop-in
  `10-nl-limits.conf` с `Nice=19`, `IOSchedulingClass=idle`, `CPUQuota=35%`,
  `IOWeight=10` для `apt-daily.service`, `apt-daily-upgrade.service` и
  `unattended-upgrades.service`. Расписание таймеров задаётся в UTC, автоперезагрузка
  выключена (`Automatic-Reboot "false"`). На мастере и нодах это применяет Control API
  `POST /api/v1/update-schedule` (из Django Servers), скрипт `nl-apply-update-schedule.sh`.
- Тяжёлый unattended-upgrade на 1 vCPU всё равно может вызвать soft lockup, поэтому
  лучше 2 vCPU и от 2 до 4 ГБ RAM, обновления в спокойное время и контроль `journalctl -k`.
- Проверить `/var/run/reboot-required`, `dpkg --audit`, `unattended-upgrade --dry-run`.

## SSH

- Drop-in `/etc/ssh/sshd_config.d/00-vpn-hardening.conf`:
  `PermitRootLogin prohibit-password`, `PasswordAuthentication no`,
  `KbdInteractiveAuthentication no`, `PermitEmptyPasswords no`,
  `PubkeyAuthentication yes`, `AuthenticationMethods publickey`,
  `X11Forwarding no`, `AllowAgentForwarding no`, `MaxAuthTries 3`,
  `LoginGraceTime 20`, `ClientAliveInterval 10`, `ClientAliveCountMax 2`
  (на нодах с обратным туннелем 21601 короткий таймаут освобождает порт при обрыве).
- В `sshd_config` и `50-cloud-init.conf` убрать `PasswordAuthentication yes`; в
  `/etc/cloud/cloud.cfg` `ssh_pwauth: false`, `preserve_hostname: true`.
- `sshd -t && systemctl reload ssh`; проверять вход новой сессией, не закрывая текущую.
- Отдельный ключ для каждого node-туннеля с `restrict,port-forwarding,permitopen=...`.
- Не создавать лишних sudo-пользователей без просьбы.

## UFW и fail2ban

- `ufw default deny incoming`, `allow outgoing`; разрешить только `22/tcp`, `443/tcp`,
  `8443/tcp`, `8443/udp`, `51820/udp`, `<SUB_PORT>/tcp`. Порт 80 закрыт (ACME
  pre-hook открывает и удаляет).
- `/var/log/ufw.log` должен быть `syslog:adm 640`; если `/var/log` 755 root:syslog,
  rsyslog не может создать файл — создать заранее и перезапустить rsyslog.
- fail2ban: `[sshd] enabled=true backend=systemd maxretry=3 findtime=10m bantime=1h`;
  проверить `fail2ban-client status sshd`.
- Логи сканеров/брутфорса в `ufw.log`/auth — норма; важны баны и отсутствие входа по паролю.

## Sysctl / сеть

`/etc/sysctl.d/99-vpn-tuning.conf`:
```ini
net.core.default_qdisc = fq
net.ipv4.tcp_congestion_control = bbr
net.core.rmem_max = 16777216
net.core.wmem_max = 16777216
net.ipv4.tcp_rmem = 4096 87380 16777216
net.ipv4.tcp_wmem = 4096 65536 16777216
net.ipv4.tcp_notsent_lowat = 131072
net.ipv4.tcp_slow_start_after_idle = 0
net.ipv4.tcp_mtu_probing = 1
net.core.netdev_max_backlog = 4096
net.netfilter.nf_conntrack_max = 131072
vm.swappiness = 10
vm.vfs_cache_pressure = 50
```
- Чтобы `nf_conntrack_max` применился после reboot, добавить
  `/etc/modules-load.d/nf_conntrack.conf` с `nf_conntrack`; иначе после reboot
  значение останется 65536.
- Проверка: `sysctl net.ipv4.tcp_congestion_control net.core.default_qdisc`.
- `ip_forward=0` для Xray-прокси нормально; IPv6 у серверов может отсутствовать.

## Nginx, journald, logrotate, лишние сервисы

- Глобальный `nginx.conf`: `ssl_protocols TLSv1.2 TLSv1.3;`,
  `ssl_prefer_server_ciphers off;`, `ssl_session_tickets off;`, `server_tokens off;`,
  `worker_connections 4096;`, `worker_rlimit_nofile 65535;`.
- `journald`: `/etc/systemd/journald.conf.d/99-limits.conf` —
  `SystemMaxUse=200M`, `SystemMaxFileSize=50M`, `MaxRetentionSec=14day`.
- logrotate `/etc/logrotate.d/nl-vpn-logs` для `/var/log/x-ui/*.log` и
  `/var/log/acme-cron.log` с `su root syslog` (из-за прав `/var/log`), `copytruncate`.
- Отключить лишнее на VPS: `ModemManager`, `udisks2`, `multipathd`, `apport`,
  `fwupd-refresh.timer`, `upower`, `snapd.*` (если нет snap-пакетов). Не удалять
  метапакеты `ubuntu-server` без нужды.
- Уникальные `hostname` и `/etc/machine-id` (`systemd-machine-id-setup`), иначе клоны
  имеют одинаковый machine-id.

## Аудит (read-only)

```bash
hostnamectl; uname -r; uptime -p; free -m; df -h /
systemctl --failed --no-legend
systemctl is-active x-ui nginx fail2ban ssh cron
ss -lntup | grep -E ':(22|443|8443|51820|2096|8444|<SUB_PORT>|<PANEL_PORT>)\b'
ufw status verbose
sysctl net.ipv4.tcp_congestion_control net.core.default_qdisc net.netfilter.nf_conntrack_max
stat -c '%a %U:%G %n' /etc/x-ui /etc/x-ui/x-ui.db /root/cert/selfsteal/privkey.pem
openssl x509 -in /root/cert/selfsteal/fullchain.pem -noout -subject -enddate
/root/.acme.sh/acme.sh --list; crontab -l | grep acme
apt-get -s upgrade | grep -c '^Inst'; [ -f /var/run/reboot-required ] && cat /var/run/reboot-required
tail -n 300 /var/log/x-ui/3xui.log | grep -iE 'error|warn|403|fail'
dmesg -T | grep -iE 'oom|soft lockup|rcu.*stall|watchdog|hung task'
journalctl -p err..alert --since '24 hours ago' --no-pager | tail -n 20
```

Нормальный шум (не ошибки):
- nginx `[crit] SSL_do_handshake() failed ... unexpected ccs message` на `127.0.0.1:8444`
  — пробы REALITY/self-steal;
- `Xray ... use of closed network connection` при restart/reload;
- `observatory/burst ... nl-main read/write on closed pipe`;
- `acme.sh` `Not a directory, skipping ...`;
- 4xx/`CONNECT` сканеров в nginx access log (self-steal сайт виден сканерам);
- единичные `node traffic sync ... context deadline exceeded`.

Рекомендуется настроить (если не сделано): внешний blackbox-мониторинг подписки/портов,
алерты о сертификате/failed units/OOM/lockup, ежедневный `sqlite3 .backup` + шифрованный
оффсайт-бэкап БД/конфигов/сертификатов/acme/nginx.
