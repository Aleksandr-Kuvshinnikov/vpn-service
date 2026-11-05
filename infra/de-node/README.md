# DE (217.60.183.29): заглушка steal и прокси Telegram

- `caddy-steal.block` — блок для `/opt/remnawave/caddy/Caddyfile` (Caddy панели): сайт `steal.makefuture.space`
  с той же страницей, что `infra/stub/index.html` (страница вшита в блок как heredoc, без `{` и `}`).
  Reality на DE ходит за рукопожатием на `127.0.0.1:443` (`dest`), `serverNames` — `steal.makefuture.space`.
- `tg-proxy/` — отдельный контейнер Caddy на порту 8445 (прокси на `api.telegram.org` для бота на ru-sub).
  Сертификат берёт из общего тома `caddy_caddy-ssl-data`. В ufw порт открыт только для `94.228.166.215`.
