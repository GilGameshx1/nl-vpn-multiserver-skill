#!/usr/bin/env bash
# Read-only аудит VPN-сервера (3x-ui/Xray). Ничего не меняет.
# Запуск: sudo bash scripts/audit.sh
# Опционально: PANEL_PORT=... SUB_PORT=... LOCAL_TUNNEL_PORT=...
set -u

SUB_PORT="${SUB_PORT:-}"
PANEL_PORT="${PANEL_PORT:-}"
LOCAL_TUNNEL_PORT="${LOCAL_TUNNEL_PORT:-}"
CERT="${CERT:-/root/cert/selfsteal/fullchain.pem}"

section() { printf '\n== %s ==\n' "$1"; }

section "host"
hostname; uname -r; uptime -p
cat /etc/os-release | grep -E '^(PRETTY_NAME|VERSION_ID)=' || true

section "resources"
free -m; df -h /; df -i /

section "services"
systemctl is-active x-ui nginx fail2ban ssh cron 2>/dev/null || true
systemctl is-active node-tunnel node-tunnel-servger node-tunnel-* 2>/dev/null || true
echo "failed units:"; systemctl --failed --no-legend || true

section "updates"
echo -n "pending apt: "; apt-get -s upgrade 2>/dev/null | grep -c '^Inst '
if [ -f /var/run/reboot-required ]; then cat /var/run/reboot-required; else echo "reboot: not required"; fi
dpkg --audit 2>&1 | head -n 10 || true

section "ports"
ss -lntup 2>/dev/null | grep -E "(:22 |:443 |:8443 |:51820 |:2096 |:8444 |:${PANEL_PORT:-0} |:${SUB_PORT:-0} |:${LOCAL_TUNNEL_PORT:-0} )" || true

section "ufw"
ufw status verbose 2>/dev/null | sed -n '1,40p' || true

section "ssh"
sshd -T 2>/dev/null | grep -E '^(permitrootlogin|passwordauthentication|authenticationmethods|x11forwarding|allowagentforwarding|maxauthtries|clientaliveinterval) ' || true

section "sysctl"
sysctl net.ipv4.tcp_congestion_control net.core.default_qdisc net.core.rmem_max \
  net.netfilter.nf_conntrack_max vm.swappiness 2>/dev/null || true

section "certificates / acme"
if [ -f "$CERT" ]; then openssl x509 -in "$CERT" -noout -subject -issuer -dates; else echo "no $CERT"; fi
if [ -x /root/.acme.sh/acme.sh ]; then /root/.acme.sh/acme.sh --list 2>/dev/null; fi
crontab -l 2>/dev/null | grep -i acme || true
logrotate -d /etc/logrotate.d/nl-vpn-logs 2>&1 | grep -i error || true

section "x-ui logs (filtered)"
tail -n 300 /var/log/x-ui/3xui.log 2>/dev/null | grep -iE 'error|warn|403|panic|fail' | tail -n 25 || true
echo "note: observatory/burst warnings и closed-network при reload — нормальный шум"

section "nginx errors (tail)"
tail -n 8 /var/log/nginx/error.log 2>/dev/null || true
echo "note: SSL_do_handshake unexpected ccs на 8444 — пробы self-steal, не ошибка"

section "kernel / journal errors (24h)"
dmesg -T 2>/dev/null | grep -iE 'oom|soft lockup|rcu.*stall|watchdog|hung task' | tail -n 10 || true
journalctl -p err..alert --since '24 hours ago' --no-pager 2>/dev/null | tail -n 15 || true

section "security logs"
echo -n "ssh auth failures 24h: "
journalctl -u ssh --since '24 hours ago' --no-pager 2>/dev/null | grep -ciE 'failed password|invalid user|failed publickey'
fail2ban-client status sshd 2>/dev/null | grep -E 'Currently banned|Total banned|Banned IP' || true

section "db permissions"
stat -c '%a %U:%G %n' /etc/x-ui /etc/x-ui/x-ui.db /etc/x-ui/bot-health.json 2>/dev/null || true
