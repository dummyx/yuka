#!/bin/bash
# Optional: expose an externally managed localhost-only model server to Docker containers via
# the docker0 address. Not needed for `yuka serve`, which binds 0.0.0.0 with its own API key.
# Default: SGLang on 127.0.0.1:30000 -> 172.17.0.1:30001 (then set YUKA_BASE_URL=http://172.17.0.1:30001/v1 and YUKA_API_KEY yourself).
# Usage: serve_bridge.sh start|stop|status [listen_port] [target_port]
set -euo pipefail
CMD=${1:-start}; LPORT=${2:-30001}; TPORT=${3:-30000}
BRIDGE_IP=$(ip -4 addr show docker0 | awk '/inet /{print $2}' | cut -d/ -f1)
PIDFILE=/tmp/yuka-bridge-$LPORT.pid
case "$CMD" in
  start)
    if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then echo "bridge already running ($(cat "$PIDFILE"))"; exit 0; fi
    nohup socat TCP-LISTEN:$LPORT,bind=$BRIDGE_IP,fork,reuseaddr TCP:127.0.0.1:$TPORT >/tmp/yuka-bridge-$LPORT.log 2>&1 &
    echo $! > "$PIDFILE"; sleep 0.5
    curl -s -m 5 "http://$BRIDGE_IP:$LPORT/v1/models" | head -c 200; echo
    echo "bridge $BRIDGE_IP:$LPORT -> 127.0.0.1:$TPORT (pid $(cat "$PIDFILE"))";;
  stop) [ -f "$PIDFILE" ] && kill "$(cat "$PIDFILE")" && rm -f "$PIDFILE" && echo stopped || echo "not running";;
  status) [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null && echo "running $BRIDGE_IP:$LPORT" || echo "not running";;
esac
