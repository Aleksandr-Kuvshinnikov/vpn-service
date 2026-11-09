#!/bin/bash
# Переключает отправку кодов входа на Yandex Cloud Postbox и шлёт тестовое письмо.
# Запускать на ru-sub от root:  bash /opt/vpn/deploy/switch-email-to-postbox.sh [адрес для теста]
# Ключ вводится скрытно (read -rsp), в историю и в вывод не попадает.
# Откат при любой ошибке автоматический: env возвращается из бэкапа, backend пересоздаётся.
set -u
ENV_FILE=/opt/vpn-env/backend.env
TEST_TO=${1:-climbsupports@gmail.com}
BAK="$ENV_FILE.bak-postbox-$(date +%Y%m%d-%H%M%S)"

read -rp "Postbox access key ID: " KEY_ID
read -rsp "Postbox secret access key (ввод скрыт): " KEY_SECRET; echo
if [ -z "$KEY_ID" ] || [ -z "$KEY_SECRET" ]; then echo "Пустой ключ, выхожу"; exit 1; fi

cp -p "$ENV_FILE" "$BAK" && echo "Бэкап: $BAK"

rollback() {
  echo "ОТКАТ: возвращаю $BAK"
  cp -p "$BAK" "$ENV_FILE"
  (cd /opt/vpn && docker compose up -d --build backend >/dev/null 2>&1)
  unset KEY_ID KEY_SECRET
  exit 1
}

# Значения передаём через окружение python, а не через командную строку (чтобы не светились в ps).
KEY_ID="$KEY_ID" KEY_SECRET="$KEY_SECRET" python3 - "$ENV_FILE" <<'PY' || rollback
import os, sys
path = sys.argv[1]
want = {
    "EMAIL_SENDER": "postbox",
    "POSTBOX_ACCESS_KEY_ID": os.environ["KEY_ID"],
    "POSTBOX_SECRET_ACCESS_KEY": os.environ["KEY_SECRET"],
    "POSTBOX_FROM_EMAIL": "no-reply@makefuture.space",
}
lines = open(path, encoding="utf-8").read().splitlines()
seen = set()
out = []
for line in lines:
    k = line.split("=", 1)[0]
    if k in want:
        out.append(f"{k}={want[k]}")
        seen.add(k)
    else:
        out.append(line)
out += [f"{k}={v}" for k, v in want.items() if k not in seen]
open(path, "w", encoding="utf-8").write("\n".join(out) + "\n")
PY
unset KEY_ID KEY_SECRET
chmod --reference="$BAK" "$ENV_FILE"

cd /opt/vpn || rollback
docker compose up -d --build backend >/dev/null 2>&1 || rollback
for i in $(seq 1 20); do
  curl -sf http://127.0.0.1:8000/api/v1/health >/dev/null && break
  sleep 2
done
curl -sf http://127.0.0.1:8000/api/v1/health >/dev/null || { echo "backend не поднялся"; rollback; }

echo "Тестовая отправка на $TEST_TO ..."
# -i обязателен: без него docker exec не передаёт скрипт со stdin, python молча ничего не делает
# и код возврата 0 (так однажды «успешно» прошла отправка, которой не было).
OUT=$(docker exec -i -e TEST_TO="$TEST_TO" vpn-backend python - <<'PY'
import asyncio, os
from app.api.deps import build_email_sender

async def main():
    sender = build_email_sender()
    assert sender is not None, "отправитель не собран: проверьте ключи и версию образа"
    print("отправитель:", type(sender).__name__)
    await sender.send(os.environ["TEST_TO"], "Тест Climb (Postbox)", "Это тестовое письмо. Код: 000000")
    print("ПИСЬМО_ПРИНЯТО")

asyncio.run(main())
PY
)
echo "$OUT"
echo "$OUT" | grep -q "ПИСЬМО_ПРИНЯТО" || { echo "Постбокс не принял письмо"; rollback; }

echo "Готово: Postbox принял письмо. Проверьте входящие (и «Спам») на $TEST_TO."
echo "Откат вручную:  cp -p $BAK $ENV_FILE && cd /opt/vpn && docker compose up -d --build backend"
