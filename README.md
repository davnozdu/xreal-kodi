# xreal-kodi

[![GitHub Sponsors](https://img.shields.io/badge/GitHub%20Sponsors-%D0%BE%D1%82%20%245-EA4AAA?labelColor=24292f&logo=githubsponsors&logoColor=white)](https://github.com/sponsors/davnozdu) [![PayPal](https://img.shields.io/badge/PayPal-%D0%BF%D0%BE%D0%B4%D0%B4%D0%B5%D1%80%D0%B6%D0%B0%D1%82%D1%8C%20%D0%BF%D1%80%D0%BE%D0%B5%D0%BA%D1%82-00457C?labelColor=0070ba&logo=paypal&logoColor=white)](https://paypal.me/davnozdu) [![ЮMoney](https://davnozdu.github.io/support/badges/yoomoney.svg)](https://yoomoney.ru/to/41001241988579)

Kodi-аддон `service.xreal.handoff`: отдаёт видео из Kodi в плеер на очках **XREAL One Pro**.

Фильм, серия или телеканал стартует в Kodi → по кнопке (или автоматически) видео уходит
в приложение **XREAL Stream**, оно забирает источник у телефона и гонит H.264 по USB в очки.
Дальше играет штатный `xreal_miniplay` на очках: 3DoF, управление кнопками на дужках,
звук в очках или на телефоне — всё как при обычном запуске XREAL Stream.

## Что умеет

- **Кнопка/пункт меню.** Контекстное меню «Играть в очках XREAL», запуск из Program add-ons,
  любая физическая кнопка через keymap (`RunScript(service.xreal.handoff)`), избранное Kodi.
- **Автопередача.** Настройка «передавать автоматически при старте видео» + порог по
  длительности (трейлеры и заставки остаются в Kodi) и проверка, что очки подключены.
- **Продолжение с места.** Позиция Kodi передаётся в XREAL Stream как extra `position`,
  очки начинают с того же места.
- **DASH → HLS.** Манифест `.mpd` очкам не годится (кадров нет), поэтому аддон берёт HLS-двойник
  того же пакетировщика (`…/x.ism/.mpd` → `…/x.ism/manifest.m3u8`, `x.mpd` → `x.m3u8`) и передаёт его.
- **Любые источники:** `http(s)` (Plex, Jellyfin, YouTube, IPTV/PVR, HLS) уходят напрямую;
  локальные файлы, SMB/NFS/UPnP и прочие пути Kodi поднимаются локальным HTTP-прокси
  с поддержкой Range — XREAL Stream забирает их как обычный http-поток.
- **Без проверки очков.** Kodi отдаёт плееру ссылку, дальше решает XREAL Stream: есть очки —
  стримит в них, нет — играет локально. Если запуск сорвался, Kodi продолжает с той же позиции.

## Установка через репозиторий (автообновление)

Репозиторий: <https://github.com/davnozdu/xreal-kodi>, индекс — GitHub Pages
<https://davnozdu.github.io/xreal-kodi/addons.xml>.

1. Один раз поставить сам репозиторий: на телефоне
   **Add-ons → Install from zip file** → `Download/repository.xreal.handoff-1.0.0.zip`.
2. Дальше `service.xreal.handoff` живёт в **Add-ons → My add-ons → Program add-ons** и Kodi
   подтягивает новые версии сам (проверка обновлений при старте).
3. Первый запуск после установки — перезапустить Kodi, чтобы стартовал сервис. В логе будет
   `[xreal-handoff] service ready`.

Обновление версии: поднять `version` в `service.xreal.handoff/addon.xml`, затем `python3 build.py`
(пересобирает zip, `docs/addons.xml` и `.md5`) и закоммитить `docs/` — Pages отдаст новое в течение минуты.

## Сборка и отладка без репозитория

```bash
python3 build.py            # dist/*.zip + docs/ (index и zips для Pages)
python3 build.py --deploy   # плюс залить аддон на телефон по adb
```

Требования: Kodi 21+ на Android, установленный **XREAL Stream** (`org.xrealstream`) 0.2.4+,
прошивка очков с лаунчером и `xreal_miniplay` из `xreal-one-pro-player`.

## Как пользоваться

| Способ | Как |
| --- | --- |
| Контекстное меню | долгое нажатие на фильм/серию → **Играть в очках XREAL** |
| Program add-ons | Add-ons → Program add-ons → **XREAL Handoff** |
| Кнопка | `userdata/keymaps/xreal-handoff.xml`, шаблон в `resources/keymaps/`: `<f4>RunScript(service.xreal.handoff)</f4>` |
| Избранное | добавить аддон в Favourites — запуск одним тапом с домашнего экрана |
| Автоматически | Settings аддона → «Передавать в очки автоматически при старте видео» |

Настройки аддона: автопередача, порог длительности, «только при подключённых очках»,
передача позиции, уведомление после передачи.

## Как это работает внутри

```
Kodi (Python)                     Android                     очки
─────────────────────────────────────────────────────────────────────
service.py  ── монитор плеера ─┐
  ├─ proxy.py (127.0.0.1:port) │  StartAndroidActivity(VIEW, uri, extras)
  ├─ link.py  (control socket) │ ─────────────────────────► org.xrealstream
  └─ handoff.py ───────────────┘                              │ TCP 8764 START
                                                              ▼
                                                        xreal_miniplay
```

Kodi запускает каждый скрипт в отдельном интерпретаторе, поэтому сервис держит
HTTP-прокси и сокет управления, а кнопка/контекстное меню посылают ему команду
через loopback (`special://profile/addon_data/service.xreal.handoff/control.json`).

## Важные детали Android/Kodi (проверено на устройстве)

- `StartAndroidActivity(package,intent,dataType,dataURI,flags,extras,action,category,className)` —
  extras передаются JSON-массивом `{"type","key","value"}`. **Kodi 21 поддерживает только
  `string`/`boolean`/`int`**: на `long` пишет `Intent extras data type (long) not implemented`
  и выбрасывает значение. В extras попадают `title` и `position` (мс, `int`).
- **Kodi 21 не умеет отдавать `file://`**: `FileUriExposedException`, intent уходит с пустым
  `dat=`. Переделку в `content://` через FileProvider добавили в Kodi 22, поэтому на 21.x
  локальные файлы идут через прокси, а на 22+ аддон сам отдаёт `file:///storage/...`
  (см. `handoff.kodi_major()`).
- HTTP-источники (Plex/Jellyfin/IPTV) не проксируются — XREAL Stream тянет их сам.

## Диагностика

```bash
adb shell 'grep -i xreal-handoff /sdcard/Android/data/org.xbmc.kodi/files/.kodi/temp/kodi.log | tail'
adb logcat -s XrealStream:*        # START/STATUS, "First frame", "audio aligned"
```
В логе аддон печатает строку вида
`button handoff: <path> -> <url> (<позиция>)` и саму команду `StartAndroidActivity(...)`.

Типичные причины отказа (аддон показывает их тостом):
- «Очки не найдены» — нет USB-связи, `169.254.1.1:8764` не отвечает.
- «Плагин вернул служебный путь (plugin://)» — видео-аддон не развернул ссылку;
  нужен источник с прямым URL, сетевой путь или файл.
- «Локальный HTTP-прокси не запустился» — сервис не работает (Kodi не перезапущен).

## Статус

Проверено вживую на OnePlus 15 + XREAL One Pro: Kodi 23.0-ALPHA1 (nightly) —
локальный файл, передача с позиции 5.8 с, `START 5773 → OK`, первый кадр 1920×1080,
звук синхронизирован. На Kodi 21.2 тот же путь работает через прокси.

## Поддержать проект

Проект делается в свободное время и бесплатно. Если он сэкономил вам время — можно отблагодарить:

[![GitHub Sponsors](https://img.shields.io/badge/GitHub%20Sponsors-%D0%BE%D1%82%20%245-EA4AAA?labelColor=24292f&logo=githubsponsors&logoColor=white)](https://github.com/sponsors/davnozdu) [![PayPal](https://img.shields.io/badge/PayPal-%D0%BF%D0%BE%D0%B4%D0%B4%D0%B5%D1%80%D0%B6%D0%B0%D1%82%D1%8C%20%D0%BF%D1%80%D0%BE%D0%B5%D0%BA%D1%82-00457C?labelColor=0070ba&logo=paypal&logoColor=white)](https://paypal.me/davnozdu) [![ЮMoney](https://davnozdu.github.io/support/badges/yoomoney.svg)](https://yoomoney.ru/to/41001241988579)

Спонсорство по желанию: код и релизы остаются открытыми для всех.
