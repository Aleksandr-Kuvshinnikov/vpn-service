# Поиск: Google Search Console и Яндекс Вебмастер

Сайт: `https://makefuture.space` (адрес без `www`: `www` отдаёт 301 на него). Файлы для поисковиков:
`/robots.txt`, `/sitemap.xml` (главная, `/apps`, `/download`). Название сайта в Google берётся из разметки
`WebSite` на главной (`name: Climb`, `alternateName: Climb Connect`), у каждой страницы свои `title`,
`description`, `canonical` и Open Graph. Страницы `/paid`, `/paid-fail`, `/success`, `/fail`, `/files`, `/api`
закрыты и в `robots.txt`, и (оплата) `noindex`.

Подтверждать владение удобнее всего **записью DNS TXT** на домене `makefuture.space`: она работает для всего
домена, в том числе для `www`, и не зависит от файлов на сервере.

## Google Search Console

1. Откройте <https://search.google.com/search-console> и войдите в нужный Google-аккаунт.
2. «Добавить ресурс» → тип **«Домен»** (левая колонка) → введите `makefuture.space` → «Продолжить».
3. Google покажет строку вида `google-site-verification=XXXXXXXX`. Скопируйте её целиком.
4. reg.ru: «Мои домены и услуги» → домен `makefuture.space` → **«DNS-серверы и управление зоной»**
   → «Добавить запись»:
   - тип **TXT**;
   - субдомен: `@` (корень домена);
   - значение: строка `google-site-verification=...` (без кавычек).
   Сохраните. У домена уже есть TXT-запись SPF (`v=spf1 ...`): её **не трогайте** и не заменяйте, добавляется
   отдельная запись TXT.
5. Подождите 5–30 минут (иногда до нескольких часов) и нажмите в Google «Подтвердить».
6. Отправка sitemap: слева «Файлы Sitemap» → в поле `sitemap.xml` → «Отправить». Статус должен стать
   «Успешно», найдено 3 URL.
7. Запрос индексации: сверху в строке поиска вставьте `https://makefuture.space/` → «Проверка URL» →
   «Запросить индексирование». Повторите для `https://makefuture.space/apps` и `/download`
   (запрос на страницу занимает до минуты, в день лимит около десяти запросов).
8. Название в выдаче Google обновляет сам: на это уходит от нескольких дней до пары недель. Ускорить нельзя,
   но проверка URL покажет, видит ли Google разметку и `title`.

## Яндекс Вебмастер

1. Откройте <https://webmaster.yandex.ru>, войдите (аккаунт Яндекса) → «Добавить сайт» → адрес
   `https://makefuture.space` → «Добавить».
2. Подтверждение: выберите способ **«DNS-запись»**. Яндекс покажет значение вида `yandex-verification: XXXXXXXXXXXX`.
3. reg.ru → управление зоной → «Добавить запись»: тип **TXT**, субдомен `@`, значение
   `yandex-verification: XXXXXXXXXXXX` (как показал Яндекс, с пробелом после двоеточия, без кавычек). Это ещё
   одна отдельная TXT-запись рядом с SPF и записью Google.
4. Через 5–30 минут нажмите «Проверить». После подтверждения сайт появится в списке.
5. Sitemap: «Индексирование» → «Файлы Sitemap» → добавьте `https://makefuture.space/sitemap.xml`.
6. Переобход: «Индексирование» → «Переобход страниц» → вставьте адреса `https://makefuture.space/`,
   `/apps`, `/download` (до 20 адресов в сутки).
7. Название сайта и значок: «Инструменты» → «Данные о сайте» → название `Climb` (если Яндекс предложит
   форму). Фавикон (`/favicon.ico`, `/favicon.png`) Яндекс подхватывает сам при очередном переобходе.
8. Регион сайта («Информация о сайте» → «Региональность») можно оставить «Россия».

## Проверка после публикации

```bash
curl -s https://makefuture.space/robots.txt
curl -s https://makefuture.space/sitemap.xml
curl -s https://makefuture.space/ | grep -E "<title>|canonical|og:title|application/ld\+json"
curl -sI https://www.makefuture.space/ | grep -iE "^HTTP|^location"
```

Проверить разметку: <https://search.google.com/test/rich-results> (вставьте адрес главной): `WebSite` должен
определиться. Проверить Open Graph: <https://developers.facebook.com/tools/debug/> или предпросмотр в Telegram
(отправьте ссылку себе в «Избранное»).

## Обновление версии на сайте

После нового релиза (`deploy/release/app_release.json`) выполните `python deploy/release/sync_site.py`:
скрипт обновит версию, размер, имя файла и SHA-256 в `index.html` и `download.html`. Затем скопируйте страницы
на сервер (см. `docs/deploy.md`, «Релизы приложения»).
