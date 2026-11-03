# ru-sub: российский VPS (94.228.166.215)

Два независимых Docker-сервиса, оба в `network_mode: host`, с `restart: unless-stopped`.
VPN/Xray на этом сервере нет: он только пересылает трафик и проксирует подписки.

| Сервис | Каталог на сервере | Порты | Назначение |
|---|---|---|---|
| `subproxy` | `/opt/subproxy` | 80, 443 | Caddy: `sub.makefuture.space/api/sub/*` проксируется на `https://steal.makefuture.space:8444` (польская нода, дальше на панель). Все остальные пути обрываются (`abort`). Сертификат Let's Encrypt выпускается и продлевается автоматически. Второй сайт `climbvpn.makefuture.space` (API бэкенда и бота) проксируется на `127.0.0.1:8000`, `/api/v1/internal/*` и документация закрыты (404), см. `docs/deploy.md`. Третий сайт `makefuture.space` (и `www.` с редиректом) отдаёт статичную страницу-визитку (для платёжки), см. раздел «Визитка» ниже. |
| `relay` | `/opt/relay` | 8443 | nginx `stream`: чистый TCP-ретранслятор `:8443 -> 217.60.33.160:443` без расшифровки. Через него клиенты VPN подключаются к ноде по российскому IP. |

Прочее на сервере: sshd слушает **49222** (вход только по ключу), ufw разрешает 49222, 80, 443, 8443
(остальное закрыто).

## Структура репозитория

```
infra/ru-sub/
  relay/      nginx.conf, docker-compose.yml
  subproxy/   Caddyfile, docker-compose.yml, site/index.html (визитка)
```

В репозитории нет `/opt/subproxy/data`: там лежат ключи ACME-аккаунта и сертификаты. Их не копировать и не коммитить.

## Визитка на `makefuture.space`

Платёжке нужен сайт на корневом домене (поддомены она не принимает), поэтому A-записи `@` и `www` в Рег.ру
указывают на ru-sub (`94.228.166.215`). Caddy (`subproxy`) отдаёт статику из `/opt/subproxy/site`
(в контейнере `/srv/site`, том смонтирован только для чтения):

- `/` — `site/index.html` (в репозитории `infra/ru-sub/subproxy/site/index.html`); правки текста и реквизитов
  самозанятого вносятся там же и копируются на сервер, перезапуск не нужен (файл читается при каждом запросе);
- `/<имя>` — файлы подтверждения домена из `/opt/subproxy/site/verify/<имя>`. Один сегмент пути, имя из букв,
  цифр, `.`, `_`, `-` и не с точки; нет файла — 404. Файл FreeKassa достаточно положить в эту папку,
  Caddy и контейнер трогать не нужно: `scp -P 49222 файл root@94.228.166.215:/opt/subproxy/site/verify/`;
- картинки визитки (`logo-mark.png`, `logo-mark.webp`, `favicon.png`, `favicon.ico`, `apple-touch-icon.png`) — только
  эти имена, они лежат рядом с `index.html`. Исходник `logo-source.png` хранится в репозитории и на сервер не
  копируется. Знак вырезан из исходника скриптом (яркость переведена в прозрачность), шрифт «climb» — системный
  геометрический стек без внешних файлов;
- `/success` и `/fail` (с косой чертой на конце и с параметрами тоже) — адреса возврата платёжки, 302 на
  `https://t.me/getclimbvpn_bot`; в кабинете платёжки указываются как Success URL и Fail URL;
- всё остальное на этом домене — 404, `www.makefuture.space` перенаправляет на `https://makefuture.space`.

`climbvpn.makefuture.space` статику не отдаёт: там по-прежнему только health и вебхуки платёжек.
Первый раз каталоги создаются так: `mkdir -p /opt/subproxy/site/verify`; после правки `docker-compose.yml` (том `site`)
контейнер пересоздаётся командой `cd /opt/subproxy && docker compose up -d`.

## Запуск (с нуля)

```bash
# relay
mkdir -p /opt/relay
cp relay/nginx.conf relay/docker-compose.yml /opt/relay/
docker run --rm -v /opt/relay/nginx.conf:/etc/nginx/nginx.conf:ro nginx:alpine nginx -t   # проверка конфига
ufw allow 8443/tcp
cd /opt/relay && docker compose up -d

# subproxy
mkdir -p /opt/subproxy/data
cp subproxy/Caddyfile subproxy/docker-compose.yml /opt/subproxy/
ufw allow 80/tcp && ufw allow 443/tcp          # нужны для выпуска сертификата (HTTP-01)
cd /opt/subproxy && docker compose up -d
```

DNS: `sub.makefuture.space` -> `94.228.166.215` (A-запись, AAAA нет).

## Применить изменение конфига

- `relay`: после правки `nginx.conf` проверить его командой `nginx -t` (см. выше) и применить без разрыва соединений:
  `docker exec relay nginx -s reload`. Файл править «на месте» (`cat > /opt/relay/nginx.conf`, не `mv`/замена файла):
  контейнер смонтировал конкретный inode и иначе будет видеть старое содержимое. `docker compose up -d` на изменение
  одного лишь содержимого файла не реагирует; полный перезапуск (рвёт открытые соединения): `docker compose restart relay`.
- `subproxy`: в `Caddyfile` стоит `admin off`, поэтому `caddy reload` не работает; нужен `docker compose restart subproxy`.

## Откат

```bash
# relay
cd /opt/relay && docker compose down
ufw delete allow 8443/tcp

# subproxy
cd /opt/subproxy && docker compose down          # данные в /opt/subproxy/data остаются
```

Не использовать `docker compose down -v` и не удалять `/opt/subproxy/data` без необходимости:
повторный выпуск сертификата упирается в лимиты Let's Encrypt.

## Проверка

```bash
ss -tlnp | grep -E ':(80|443|8443)\b'
# relay: TLS через ретранслятор (ожидается TLSv1.3, Verification: OK)
echo | openssl s_client -connect 94.228.166.215:8443 -servername steal.makefuture.space 2>/dev/null | grep -E 'Protocol|Verification'
# subproxy: ответ панели (404 для несуществующего id), корень обрывается
curl -s -o /dev/null -w '%{http_code}\n' https://sub.makefuture.space/api/sub/x
```

## Зависимости и особенности

- `subproxy` ходит на ноду по `https://steal.makefuture.space:8444`. Этот порт на ноде открыт в ufw только для `94.228.166.215`.
- Через `relay` нода видит все подключения с IP ru-sub, а не с адресов клиентов.
- `relay` повторяет неудачное подключение к ноде (потерянный SYN): `proxy_connect_timeout 2s`, `proxy_next_upstream on`,
  `proxy_next_upstream_tries 3`, апстрим из двух одинаковых записей с `max_fails=0` (без него одна ошибка помечала бы
  запись «недоступной» на 10 с). Повтор делается только до передачи данных. Причина: кратковременные потери/перегрузка
  на стороне хостера ноды (22.10.2026 ~08:07–08:15 UTC, таймауты `upstream timed out … while connecting to upstream`).
- В панели `SUB_PUBLIC_DOMAIN` указывает на `sub.makefuture.space/api/sub`.
- Хост VPN «через RU» в панели: адрес `94.228.166.215`, порт 8443, SNI `steal.makefuture.space`.
