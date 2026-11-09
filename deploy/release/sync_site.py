#!/usr/bin/env python3
"""Подставляет версию, размер и SHA-256 релиза из `app_release.json` в страницы сайта.

Запуск из корня репозитория после обновления `deploy/release/app_release.json`:

    python deploy/release/sync_site.py

Меняет `infra/ru-sub/subproxy/site/index.html` (подпись под кнопкой «Скачать для Windows») и
`download.html` (версия, размер, имя файла, ссылки, контрольная сумма). Повторный запуск ничего не
меняет. Затем скопировать страницы на сервер в `/opt/subproxy/site/` (см. docs/deploy.md, «Релизы»).
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RELEASE = ROOT / "deploy" / "release" / "app_release.json"
SITE = ROOT / "infra" / "ru-sub" / "subproxy" / "site"


def sub_once(pattern: str, repl: str, text: str, what: str, flags: int = 0) -> str:
    new, count = re.subn(pattern, repl, text, flags=flags)
    if count < 1:
        sys.exit(f"Не найдено место для обновления: {what}")
    return new


def main() -> None:
    release = json.loads(RELEASE.read_text(encoding="utf-8"))
    version = release["latest"]
    size = int(release["size"])
    sha = release["sha256"].lower()
    installer = release["installer_url"].rsplit("/", 1)[-1]
    mb = size / (1024 * 1024)
    size_short = f"{round(mb)}"  # главная: «23 МБ»
    size_long = f"{mb:.1f}".replace(".", ",")  # страница загрузки: «23,4 МБ»

    index = SITE / "index.html"
    text = index.read_text(encoding="utf-8")
    text = sub_once(
        r"<!--rel:version-->.*?<!--/rel-->", f"<!--rel:version-->{version}<!--/rel-->", text, "версия на главной"
    )
    text = sub_once(
        r"<!--rel:size-->.*?<!--/rel-->", f"<!--rel:size-->{size_short}<!--/rel-->", text, "размер на главной"
    )
    index.write_text(text, encoding="utf-8", newline="")

    download = SITE / "download.html"
    text = download.read_text(encoding="utf-8")
    text = sub_once(r"(<b>Версия:</b> )[0-9.]+", rf"\g<1>{version}", text, "версия на /download")
    text = sub_once(r"(<b>Размер:</b> )[0-9,]+ МБ", rf"\g<1>{size_long} МБ", text, "размер на /download")
    text = sub_once(r"Climb-Setup-\d+\.\d+\.\d+\.exe", installer, text, "имя файла")
    text = sub_once(r'(<code class="hash">)[0-9a-f]{64}(</code>)', rf"\g<1>{sha}\g<2>", text, "SHA-256")
    download.write_text(text, encoding="utf-8", newline="")
    print(f"Сайт обновлён: версия {version}, {size_short} МБ ({size_long} МБ), {installer}")


if __name__ == "__main__":
    main()
