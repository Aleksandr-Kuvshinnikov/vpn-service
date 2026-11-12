# Деплой на ru-sub (94.228.166.215)

Бэкенд, бот и Postgres живут в одном `docker-compose.yml` на российском VPS `ru-sub`. Снаружи доступен
только Caddy (443), всё остальное слушает localhost или внутреннюю сеть Docker.

```
Интернет ──443──► Caddy (контейнер subproxy, network_mode: host)
                    ├─ sub.makefuture.space      /api/sub/*  ──► панель https://m5g.makefuture.space (DE) напрямую
                    ├─ climbvpn.makefuture.space             ──► 127.0.0.1:8000 (backend)
                    └─ makefuture.space (и www)              ──► статика /opt/subproxy/site (визитка)
                                                                    │  внутренняя сеть compose
                                  bot ──http://backend:8000/api/v1──┤
                                                                    └──► db (Postgres, порт наружу не открыт)

backend ──► https://m5g.makefuture.space (панель Remnawave, напрямую)
backend, bot ──► tg-gw (nginx stream, имя steal.makefuture.space в сети compose)
                   ──► DE :8445 (основной) / PL :8445 (запасной) ──► api.telegram.org
```

Подписки идут напрямую в панель, а не через польскую ноду: так они не зависят от PL (5.11.2026 PL
был недоступен, и подписка отвечала 502). Прежний маршрут через PL `:8444` оставлен в `Caddyfile`
закомментированной строкой как запасной.

Почему Telegram через прокси: с ru-sub `api.telegram.org` доступен нестабильно (часть адресов
Telegram блокируется, 5 из 5 запросов по умолчанию уходили в таймаут). С польской ноды он отвечает за 60–90 мс.

## Файлы на сервере

| Путь | Что |
|---|---|
| `/opt/vpn` | клон репозитория (`git clone`), здесь запускается `docker compose` |
| `/opt/vpn-env/{db,backend,bot}.env` | секреты, права `600`, владелец root, **не в git** |
| `/opt/vpn-backups` | дампы Postgres (7 дней) |
| `/opt/subproxy` | уже существующий Caddy, его `Caddyfile` берётся из `infra/ru-sub/subproxy/` |

## Env-файлы (названия переменных; значения не хранятся в репозитории)

`/opt/vpn-env/db.env`
- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`

`/opt/vpn-env/backend.env`
- БД: `DB_HOST=db`, `DB_PORT=5432`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` (те же значения, что в `db.env`)
- Токены сайта: `JWT_SECRET`, `JWT_ALGORITHM`, `ACCESS_TOKEN_TTL_MINUTES`, `REFRESH_TOKEN_TTL_DAYS`, `COOKIE_SECURE=true`
- Панель: `REMNAWAVE_BASE_URL=https://m5g.makefuture.space`, `REMNAWAVE_API_TOKEN`, `REMNAWAVE_SQUAD_UUID`, `REMNAWAVE_TIMEOUT`
- Бот: `INTERNAL_API_TOKEN`, `BOT_TOKEN`, `TELEGRAM_API_URL=https://steal.makefuture.space:8445`
- Остальное: `TRIAL_DAYS`, `DEVICE_LIMIT`, `PAYMENT_PROVIDER`, `PAYMENTS_ENABLED=false`

`/opt/vpn-env/bot.env`
- `BOT_TOKEN`, `INTERNAL_API_TOKEN` (тот же, что в `backend.env`), `SUPPORT_CONTACT=@climbsupport`,
  `TELEGRAM_API_URL=https://steal.makefuture.space:8445`
- `DOCS_OFFER_URL`, `DOCS_PRIVACY_URL` (необязательно): ссылки на пользовательское соглашение и политику
  конфиденциальности. Если не заданы, кнопка «Документы» и строка про оферту в «Тарифах» скрыты.
- `BONUS_CHANNEL=@имя_канала` (необязательно): канал для бонуса «+5 дней за подписку». Бот должен быть
  администратором канала (проверка через getChatMember). Пусто — кнопки бонуса нет. Число дней задаёт
  бэкенд: `CHANNEL_BONUS_DAYS` в `backend.env` (по умолчанию 5; в текстах бота `BONUS_DAYS` должно совпадать).
- `ADMIN_IDS=980017644` (необязательно): Telegram ID через запятую, кому доступна команда `/stats`.
- `API_URL` задавать не нужно: compose подставляет `http://backend:8000/api/v1`.

### Бот: оформление, баннеры, профиль

Экраны бота — фото-сообщения: баннер 1280×640 + подпись (до 1024 символов) + inline-кнопки. При навигации
бот правит то же сообщение (`editMessageMedia`); `file_id` баннеров кэшируется в памяти по SHA-256 файла.
Баннеры лежат в `bot/assets/banners/` (копия `paid.png` — в `backend/app/assets/`, её шлёт бэкенд в
уведомлении об оплате) и генерируются `python tools/make_banners.py` из каталога `bot/` (Pillow, шрифт
Bahnschrift). Там же создаются `bot/assets/avatar.png` (640×640) и `bot/assets/description.png` (640×360).

Эмодзи экранов (по одному): 🏠 меню, 🎁 пробный период и бонус, 💳 тарифы и оплата, ✅ оплата получена,
👤 подписка, 🔑 ключ, 📲 как подключить, 📱 устройства, 💬 поддержка, 📄 документы, ⚠️ ошибки. Цвета кнопок
(Bot API 9.4+, aiogram 3.31): главное действие `primary`, «Оплатить» и пробный период `success`,
подтверждение «Отключить все» `danger`.

При старте бот сам выставляет название, описания, команды и кнопку меню (`setMyName`, `setMyDescription`,
`setMyShortDescription`, `setMyCommands`, `setChatMenuButton`), только если они отличаются от текущих.
Вручную в BotFather: `/mybots` → бот → Edit Bot → **Edit Botpic** → отправить `bot/assets/avatar.png`;
там же **Edit Description Picture** → отправить `bot/assets/description.png`.

## Первый запуск

```bash
git clone <репозиторий> /opt/vpn && cd /opt/vpn
install -d -m 700 /opt/vpn-env            # затем создать три env-файла, chmod 600
docker compose up -d --build
docker compose ps                          # db, backend — healthy, bot — Up
curl -s http://127.0.0.1:8000/api/v1/health
```

Миграции выполняются при каждом старте backend (`alembic upgrade head`).

Затем Caddy: добавить блок `climbvpn.makefuture.space` из `infra/ru-sub/subproxy/Caddyfile` в
`/opt/subproxy/Caddyfile` и перезапустить контейнер (`admin off`, перечитать конфиг на лету нельзя):

```bash
cd /opt/subproxy && docker compose restart       # sub.makefuture.space пропадёт на пару секунд
```

DNS: A-запись `climbvpn.makefuture.space → 94.228.166.215` должна появиться до запуска, иначе
Let's Encrypt не выпустит сертификат. Снаружи открыто только `/api/v1/health` и
`/api/v1/payments/webhook/*` (кроме `/api/v1/payments/webhook/fake`), всё остальное отвечает 404.
Когда появится сайт, нужные пути открываются отдельно в блоке `@open`.

## Шлюз к Telegram (tg-gw)

Контейнер `tg-gw` (`nginx:alpine`, конфиг `infra/ru-sub/tg-gw/nginx.conf`) стоит в сети `vpn_default` и имеет
сетевой псевдоним `steal.makefuture.space`. Поэтому `TELEGRAM_API_URL=https://steal.makefuture.space:8445`
в `bot.env` и `backend.env` не меняется, а бот и backend попадают на шлюз, а не на публичный адрес.
Шлюз только перекладывает TCP (nginx `stream`): TLS идёт насквозь до Caddy на ноде, токен бота шлюз не видит.

- upstream: `217.60.183.29:8445` (DE, основной; `max_fails=2 fail_timeout=30s`), `217.60.33.160:8445` (PL, `backup`).
- На обеих нодах блок `https://steal.makefuture.space:8445` проксирует на `api.telegram.org`, журнал доступа
  выключен, порт открыт в ufw только для `94.228.166.215`. Сертификат нужен на обеих нодах (см. ниже про steal).
- Проверка изнутри: `docker exec vpn-bot python -c "import urllib.request as u; u.urlopen('https://steal.makefuture.space:8445/bot0:x/getMe')"`
  должна вернуть HTTP 401 (Telegram ответил, токен неверный).
- Проверка переключения: на 120 секунд заблокировать DE:8445 правилом в `DOCKER-USER`
  (`iptables -I DOCKER-USER 1 -d 217.60.183.29 -p tcp --dport 8445 -j REJECT --reject-with tcp-reset`)
  с автоснятием; запросы идут на PL.

Токен бота идёт в пути запроса (`/bot<токен>/метод`), поэтому: порт открыт только для ru-sub, журнал доступа
выключен (`log { output discard }`), а в глобальных настройках Caddy из всех записей журнала вырезаются
`request>uri` и `request>headers` (сообщения об ошибках Caddy печатают запрос целиком).

## Relay на ru-sub (nginx stream)

Контейнер `relay` (`nginx:alpine`, `network_mode: host`, `/opt/relay/nginx.conf`, копия в `infra/ru-sub/relay/`)
перекладывает TCP, ничего не расшифровывая. Порты открыты в ufw для всех (кроме 2087):

| Порт на ru-sub | Куда | Что |
|---|---|---|
| 8443 | PL `217.60.33.160:443` | Reality tcp, Польша |
| 8447 | PL `:8447` | XHTTP + Reality, Польша |
| 2053 | DE `217.60.183.29:8448` | Reality tcp + Vision, Германия |
| 2083 | DE `:8449` | XHTTP + Reality, Германия |
| 2087 | PL `:2087` | LTE-вход, только с `84.201.146.86` (VM в Yandex Cloud) |

Каждый upstream записан дважды (`max_fails=0`): так nginx повторяет подключение при обрыве. Изменение
применяется без разрыва текущих сессий: `docker exec relay nginx -t && docker exec relay nginx -s reload`.

## LTE-вход через Yandex Cloud

Для мобильного интернета (белые списки) есть хост «🇵🇱 LTE Польша»: клиент подключается к VM в Yandex Cloud
(`84.201.146.86:443`, nginx stream), VM пересылает на ru-sub `:2087`, ru-sub на PL `:2087` (inbound
`LTE-XHTTP-REALITY`, XHTTP + Reality). Хост виден только участникам внутреннего сквада «Тестеры».

- Цепочка идёт через ru-sub, потому что трафик PL ↔ сеть Yandex Cloud не проходит (пакеты PL до VM теряются
  на пути; 5.11.2026 так и не выяснили, на чьей стороне).
- ufw на ru-sub: порт 2087 только для `84.201.146.86`. ufw на PL: 2087 для `94.228.166.215` (ru-sub) и
  для `84.201.146.86` (прямой путь, не работает, оставлен).
- Конфиг VM: `/etc/nginx/nginx.conf`, upstream `94.228.166.215:2087`; бэкап прежнего `.bak-20261105-lte`.
- Новый inbound нужно включить на PL-ноде в «Active inbounds», иначе порт 2087 не слушается.
- Проверка без телефона: `ssh -N -L 18443:84.201.146.86:443 ru-sub`, затем клиент Xray с адресом `127.0.0.1:18443`.

## Заглушка steal на DE и независимость Германии от PL

Reality маскируется под `steal.makefuture.space` и обращается к сайту `dest` при каждом рукопожатии. Раньше
у инбаундов `de-profile` `dest` указывал на PL (`217.60.33.160:443`), и при недоступности PL переставала
работать и Германия. Теперь:

- A-запись `steal.makefuture.space` ведёт на DE (`217.60.183.29`);
- в обоих инбаундах `de-profile` (`DE_VLESS_REALITY`, `DE_XHTTP_REALITY`) `dest` = `127.0.0.1:443`,
  `serverNames` = `steal.makefuture.space`;
- на DE в `/opt/remnawave/caddy/Caddyfile` есть блок `steal.makefuture.space` (`infra/de-node/caddy-steal.block`)
  со страницей-заглушкой (`infra/stub/index.html`); сертификат выдаёт Let's Encrypt по HTTP-01 на порту 80;
- на DE отдельный контейнер `tg-proxy` (`infra/de-node/tg-proxy/`) обслуживает порт 8445 для Telegram.

Проверено 5.11.2026: при блокировке на DE исходящих `tcp:443` к PL на 120 секунд подключения через
ru-sub `:2053` и `:2083` продолжали работать, счётчик правила остался нулевым.

PL не может сам продлить сертификат `steal` по HTTP-01 (A-запись указывает на DE), поэтому сертификат
синхронизируется с DE:
- DE (Caddy выпускает и продлевает сертификат) раз в сутки запускает `/opt/steal-sync/sync.sh`
  (cron `17 4 * * *`, журнал `/var/log/steal-sync.log`): по ключу `id_sync` кладёт `steal.crt` и `steal.key`
  на ноды из `/opt/steal-sync/nodes.txt` (сейчас одна: PL), на PL их принимает `/opt/selfsteal/recv-cert.sh`.
- На PL в `/opt/selfsteal/Caddyfile` блоки `:9443`, `:8444` и `:8445` используют
  `tls /certs/steal.crt /certs/steal.key` (каталог `/opt/selfsteal/certs`). Свой выпуск через ACME на PL отключён.
- Caddy на PL запущен с `admin off`: после замены сертификата `recv-cert.sh` сам делает `docker restart selfsteal`; после правки Caddyfile нужен
  ручной `docker restart selfsteal` (reload невозможен). Новую ноду добавляют строкой в `nodes.txt` и публичным
  ключом в `authorized_keys` с принудительной командой приёма.
- Проверка: `echo | openssl s_client -connect 217.60.33.160:8445 -servername steal.makefuture.space | openssl x509 -noout -enddate`
  должна показывать срок, совпадающий с DE.
- Ввод в действие 7.11.2026: блоки 8444/8445 переведены на общий сертификат (до 3.02.2027), cron поставлен.

## Почта: отправители писем

Код входа в приложение отправляет `EMAIL_SENDER` (`backend.env`): `console` (только dev), `smtp`, `unisender`
(HTTPS API Unisender Go) или `postbox` (HTTPS API Yandex Cloud Postbox). Сейчас на проде — `unisender`.

**Postbox** (`app/integrations/email/postbox.py`, `POST https://postbox.cloud.yandex.net/v2/email/outbound-emails`,
подпись AWS Signature V4, регион `ru-central1`, сервис `ses`, письмо без HTML и без отслеживания):

| Переменная | Значение |
|---|---|
| `EMAIL_SENDER` | `postbox` |
| `POSTBOX_ACCESS_KEY_ID` | идентификатор статического ключа сервисного аккаунта (роль `postbox.sender`) |
| `POSTBOX_SECRET_ACCESS_KEY` | секретная часть ключа (секрет) |
| `POSTBOX_FROM_EMAIL` | `no-reply@makefuture.space` (по умолчанию), адрес должен быть создан и подтверждён в Postbox |
| `POSTBOX_FROM_NAME`, `POSTBOX_ENDPOINT`, `POSTBOX_TIMEOUT` | `Climb`, `https://postbox.cloud.yandex.net`, `6` |

Переключение: записать ключи в `backend.env`, поставить `EMAIL_SENDER=postbox`, пересоздать backend
(`docker compose up -d --force-recreate backend`), отправить код на свой адрес. Откат — вернуть `unisender`.

**DNS для makefuture.space.** DKIM Postbox (простая настройка) — две CNAME-записи
`egt0vph8n3alige2rdfg-1._domainkey` и `-2._domainkey` на `*.dkim.pstbx.ru` (проверено 7.11.2026: обе в DNS; статус
«Success» виден в консоли Postbox). Их нельзя удалять: нужны для ротации ключей. SPF: у домена должна быть
**одна** TXT-запись `v=spf1`; по документации Postbox в неё добавляется `include:spf.postbox.yandexcloud.net`.
Итоговое значение вместе с Unisender:

```
v=spf1 include:spf.unisender.ru include:spf.postbox.yandexcloud.net ~all
```

Раньше было `v=spf1 include:spf.unisender.ru ~all`. SPF для Postbox «рекомендуется», обязателен DKIM.

## Релизы приложения

Файл установщика лежит в `/opt/subproxy/site/files/Climb-Setup-<версия>.exe` (Caddy отдаёт только имена этого
вида), страница `/download` — `download.html` (версия, размер, SHA-256). Версию для приложения отдаёт
`GET /api/v1/app/version` из `deploy/release/app_release.json` (`latest`, `min_supported`, `installer_url`,
`sha256`, `size`); файл читается на каждый запрос, перезапуск не нужен. Порядок выпуска: собрать
`tool\build_installer.ps1` в climb-app, `scp` файл на ru-sub, сверить `sha256sum`, обновить `app_release.json`, выполнить `python deploy/release/sync_site.py` (подставит версию, размер и SHA-256 в
`index.html` и `download.html`), `git pull` в `/opt/vpn`, скопировать `index.html` и `download.html` в `/opt/subproxy/site/`. Старые версии
на сервере остаются. Текущая: **0.1.1** (минимальная поддерживаемая 0.1.0, принудительного блока нет).

## Состояние прода на 7.11.2026

- Оплата: `PAYMENT_PROVIDER=freekassa`, `PAYMENTS_ENABLED=true`, в боте оплата открыта всем
  (`PAYMENTS_ONLY_FOR` пусто); в приложении только для `APP_PAYMENTS_ONLY_FOR` (вход по почте ещё не открыт).
- Сертификат `steal` с DE синхронизируется на PL ежедневно (cron DE `17 4 * * *`).
- Почта: `EMAIL_SENDER=unisender`; код отправителя Postbox выложен, ключей нет.
- `.bak-nolegal` в `site/` остаются до одобрения сайта FreeKassa.

## Память

Фактическое потребление на ru-sub: бот ~220 МБ (aiogram тяжелее, чем казалось; лимит контейнера 256 МБ),
backend ~70 МБ (лимит 300 МБ), Postgres ~25 МБ (лимит 256 МБ). Вместе с relay и Caddy остаётся ~1,2 ГБ запаса.

## Swap

На ru-sub нет swap, а памяти 1,9 ГБ. Страховка от нехватки памяти при сборке образов:

```bash
fallocate -l 1G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
sysctl vm.swappiness=10 && echo 'vm.swappiness=10' > /etc/sysctl.d/99-swappiness.conf
```

## Бэкап Postgres

`deploy/backup.sh` делает `pg_dump | gzip` в `/opt/vpn-backups`, дамп сначала пишется во временный
файл (пустой дамп считается ошибкой), файлы старше 7 дней удаляются. Cron от root:

```
0 4 * * * REMOTE_HOST=vpn-backup-node /opt/vpn/deploy/backup.sh >> /var/log/vpn-backup.log 2>&1
```

Бэкапы на сервере лежат на том же диске, что и база, поэтому от потери сервера защищает копия на ноде.

### Копия на польскую ноду

Если задан `REMOTE_HOST`, `backup.sh` сразу после дампа отправляет файл на ноду по SSH и сверяет sha256
(приёмник печатает контрольную сумму сохранённого файла). При сбое копии скрипт завершается с кодом 2,
локальный дамп остаётся. Cron: `0 4 * * * REMOTE_HOST=vpn-backup-node /opt/vpn/deploy/backup.sh >> /var/log/vpn-backup.log 2>&1`.

- **ru-sub:** отдельный ключ `/root/.ssh/vpn_backup` (ed25519, без passphrase, используется только для
  бэкапов) и `Host vpn-backup-node` в `/root/.ssh/config` (`IdentitiesOnly yes`, `StrictHostKeyChecking yes`;
  отпечаток host key ноды записан в `known_hosts` после ручной сверки).
- **Нода:** пользователь `vpnbackup` (без пароля и sudo, `/bin/sh`: принудительная команда запускается через
  шелл) и каталог `/home/vpnbackup/backups` (700, файлы 600). В `/home/vpnbackup/.ssh/authorized_keys`
  (владелец root, 644) одна строка:
  `restrict,from="94.228.166.215",command="/usr/local/bin/vpn-backup-receive" <публичный ключ>`.
- **Приёмник** `/usr/local/bin/vpn-backup-receive` (root, 755): принимает из stdin только файл с именем
  `db-ГГГГММДД-ЧЧММСС.sql.gz` (имя берёт из `SSH_ORIGINAL_COMMAND`), пишет через временный файл, проверяет
  `gzip -t`, затем `mv`, и удаляет файлы старше 7 дней. Любая другая команда, интерактивный вход и
  forwarding отклоняются.
- ufw на ноде менять не нужно: SSH (22) уже открыт.

Дампы в `/home/vpnbackup/backups` на ноде нужно забирать оттуда вручную при восстановлении
(`scp`/`ssh root@нода`), ключ `vpnbackup` для чтения не годится.

Восстановление (в пустую базу):

```bash
gunzip -c /opt/vpn-backups/db-ГГГГММДД-ЧЧММСС.sql.gz | docker exec -i vpn-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

## Обновление и откат

```bash
cd /opt/vpn
/opt/vpn/deploy/backup.sh                  # свежий дамп перед обновлением
git pull && docker compose up -d --build
docker compose ps && docker compose logs --tail=30 backend bot
```

Откат: `git log --oneline`, затем `git checkout <прошлый коммит> && docker compose up -d --build`
(вернуться на актуальный код: `git checkout main`).
Миграции откатываются отдельно и только вручную: `docker compose exec backend alembic downgrade -1`.
Если миграция изменила данные необратимо, восстановите базу из дампа, сделанного перед обновлением.

## Доступ к панели Remnawave

Панель живёт на DE (`217.60.183.29`, `https://m5g.makefuture.space`) и **доступна из интернета всем**: Caddy на DE
просто проксирует домен на контейнер панели. Настройка лежит на DE в `/opt/remnawave/caddy/Caddyfile`
(в репозиторий не входит):

```
https://m5g.makefuture.space {
        encode
        reverse_proxy * http://remnawave:3000
}
```

В панель ходят: backend с ru-sub (API: пользователи, продление, устройства), польская нода (подписки:
Caddy на PL проксирует `/api/sub/*`), администратор из браузера. SSH-туннель для входа не нужен.
Защита админки — пароль самой панели (см. рекомендации ниже), для API — Bearer-токен.

### История: ограничение по IP (не используется)

С 1 по 2 ноября 2026 панель была закрыта правилом `@allowed remote_ip` с обрывом (`abort`) для остальных
адресов, а вход в админку шёл через SSH-туннель. Правило сняли, потому что вернули прямой вход. Если
понадобится закрыть панель снова, заверните `encode` и `reverse_proxy` в `handle @allowed { ... }`,
добавьте `handle { abort }` и перечислите адреса: ru-sub `94.228.166.215`, польскую ноду `217.60.33.160`
и `172.18.0.1` (так Caddy видит соединения из SSH-туннеля `ssh -N -L 443:127.0.0.1:443 root@217.60.183.29`;
на ПК для этого нужна строка `127.0.0.1 m5g.makefuture.space` в файле hosts). Подписки при этом продолжают
работать: они идут цепочкой `sub.makefuture.space` (ru-sub) → PL `:8444` → панель. Если у ru-sub или PL
сменится IP, панель для них закроется, и адреса в списке нужно обновить.

### Как править Caddyfile на DE

```bash
ssh root@217.60.183.29
cd /opt/remnawave/caddy
cp -p Caddyfile Caddyfile.bak-$(date +%Y%m%d)           # копия перед правкой
nano Caddyfile                                           # правка на месте: файл смонтирован в контейнер
docker exec caddy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
docker exec caddy caddy reload   --config /etc/caddy/Caddyfile --adapter caddyfile
```

Если `validate` вернул ошибку, `reload` не выполняйте: верните копию (`cat Caddyfile.bak-… > Caddyfile`).
Перезапускать контейнеры Caddy и панели при этом не нужно. Сертификат панели продлевается по HTTP-01 на порту 80.

## Если панель с ru-sub снова станет недоступна (запасной вариант)

Сейчас бэкенд ходит в панель напрямую: `REMNAWAVE_BASE_URL=https://m5g.makefuture.space`
(проверено: 200 за 0,15 с). Если доступ пропадёт, проксируем через польскую ноду, как подписки:

1. В `/opt/selfsteal/Caddyfile` добавить блок:
   ```
   https://steal.makefuture.space:8446 {
   	log {
   		output discard
   	}
   	reverse_proxy https://m5g.makefuture.space {
   		header_up Host m5g.makefuture.space
   	}
   }
   ```
2. `ufw allow from 94.228.166.215 to any port 8446 proto tcp`, перезапустить `selfsteal`.
3. В `/opt/vpn-env/backend.env`: `REMNAWAVE_BASE_URL=https://steal.makefuture.space:8446`, затем
   `docker compose up -d backend`.

Заголовки `X-Forwarded-For` и `X-Forwarded-Proto` ставит сам Caddy, а `Host` подменяется на домен панели,
поэтому панель видит обычный запрос по HTTPS. Доступ защищён Bearer-токеном панели, как и при прямом обращении.

## Когда появится настоящая платёжка

Сейчас `PAYMENTS_ENABLED=false`: создание платежа отвечает 503, бот показывает цены и «Оплата скоро появится».
Вебхуки уже созданных платежей при этом обрабатываются как обычно. Чтобы включить оплату:
подключить платёжку по `backend/docs/payments.md`, затем в `backend.env` указать `PAYMENT_PROVIDER=<имя>`,
`PAYMENTS_ENABLED=true`, в кабинете платёжки прописать `https://climbvpn.makefuture.space/api/v1/payments/webhook/<имя>`
и выполнить `docker compose up -d backend`. Убедитесь, что `PAYMENT_PROVIDER` не `fake`: у него нет подписи вебхука.

## Разработка

`docker-compose.dev.yml`: только Postgres на `127.0.0.1:5433` с переменными из корневого `.env`.
В нём исправлен путь тома (`/var/lib/postgresql/data`, раньше была опечатка `postrgresql`).
Данные, созданные до исправления, лежат в старом безымянном томе контейнера `vpn-db`, а не в `pgdata`.
Перед пересозданием контейнера снимите дамп (`pg_dump`) и восстановите его в новую базу.
