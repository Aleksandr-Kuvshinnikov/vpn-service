#!/bin/bash
# Проверка срока сертификата steal.makefuture.space, который реально отдаёт каждая нода.
# Reality пропускает запрос без своих ключей на dest, поэтому через порт ноды виден тот же сертификат,
# что получает любой посторонний клиент. Меньше THRESHOLD_DAYS дней или нет ответа — сообщение в Telegram.
# Запуск раз в сутки из cron. Секреты: /opt/vpn-env/certwatch.env (ALERT_BOT_TOKEN, ALERT_CHAT_ID);
# без них скрипт только печатает результат (проверка вручную).
set -u
SNI=steal.makefuture.space
THRESHOLD_DAYS=${THRESHOLD_DAYS:-21}
# имя адрес порт
NODES=${NODES:-"pl:217.60.33.160:443 de:217.60.183.29:8448"}
ENV_FILE=${ENV_FILE:-/opt/vpn-env/certwatch.env}
[ -r "$ENV_FILE" ] && . "$ENV_FILE"

problems=""
report=""
for n in $NODES; do
  IFS=: read -r name host port <<<"$n"
  end=$(echo | timeout 10 openssl s_client -connect "$host:$port" -servername "$SNI" 2>/dev/null \
        | openssl x509 -noout -enddate 2>/dev/null | cut -d= -f2)
  if [ -z "$end" ]; then
    problems+="${name}: сертификат не получен (${host}:${port} не отвечает)\n"
    report+="$name: НЕТ ОТВЕТА\n"
    continue
  fi
  left=$(( ( $(date -d "$end" +%s) - $(date +%s) ) / 86400 ))
  report+="$name: до $end, осталось $left дн.\n"
  if [ "$left" -lt "$THRESHOLD_DAYS" ]; then
    problems+="${name}: сертификат steal истекает через ${left} дн. (до ${end})\n"
  fi
done

printf '%b' "$report"
[ -z "$problems" ] && exit 0

msg=$(printf '⚠️ Сертификат steal\n%b' "$problems")
if [ -z "${ALERT_BOT_TOKEN:-}" ] || [ -z "${ALERT_CHAT_ID:-}" ]; then
  echo "ALERT (токен не задан, не отправлено): $msg"
  exit 1
fi
# api.telegram.org с ru-sub нестабилен: идём через прокси на DE, при неудаче — на PL (как tg-gw).
for ip in 217.60.183.29 217.60.33.160; do
  if curl -fsS -m 15 --resolve "$SNI:8445:$ip" \
       "https://$SNI:8445/bot${ALERT_BOT_TOKEN}/sendMessage" \
       --data-urlencode "chat_id=${ALERT_CHAT_ID}" --data-urlencode "text=${msg}" >/dev/null; then
    exit 1
  fi
done
echo "ALERT не отправлен ни через DE, ни через PL: $msg" >&2
exit 2
