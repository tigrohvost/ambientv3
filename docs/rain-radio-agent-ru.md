# AmbientV3 в Rain Radio

AmbientV3 заменяет музыкальные движки Rain Radio и Søvn одним офлайн-конвейером
AmbientGen v2. Публичный адрес и голосовой контур Rain Radio остаются прежними:

- страница: `http://192.144.15.152:8788/radio.html`;
- музыка: последовательный пул MP3, созданных Csound и прошедших FFmpeg QA;
- голос: `radio_say` синтезирует реплику только при активном слушателе, браузер
  воспроизводит её поверх музыки с ducking;
- Rain видит `radio_live.json`, включая число слушателей, последнюю реплику и
  текущую композицию.

Вторая станция не нужна: `nordlys.service` после миграции выключается, порт
`8769` перестаёт публиковать отдельный музыкальный движок.

## Как Rain влияет на музыку

Старые инструменты совместимы:

- `radio_set_mood` — пять осей `energy`, `brightness`, `density`, `glitch`,
  `warmth`; теперь они меняют форму, секционные кривые, BPM, лад, пульс,
  палитру, мелодическую плотность, continuity и surprise;
- `radio_steer` — переносит измеренные свойства референса в те же оси;
- `radio_melody` с `put_on_air=true` — расширенный прямой замысел: `form`,
  `character`, `melodic_presence`, `continuity`, `surprise`,
  `signature_event`, `pulse_family`, `palette`, `mood` или полный строгий
  `composition.v2` blueprint;
- `radio_say` — отдельная добровольная реплика в прямом эфире. Музыкальный
  рендер не инициирует речь автоматически.

Автоматическое преобразование mood использует три надёжных радио-формы:
`orbit_return`, `harmonic_cloud`, `two_waves`. Полный v2 blueprint сохраняет
доступ ко всем формам AmbientGen. Любой запрос проходит ту же строгую
валидацию, что и CLI: произвольный код, URL, семплы, пути и DSP-выражения не
принимаются.

## Runtime-контракты

`radio_regen.py` выбирает renderer через:

```text
RAIN_RADIO_MUSIC_ENGINE=ambientv3
PYTHONPATH=/opt/ambientv3/src
AMBIENTGEN_RADIO_ROOT=/var/lib/ambientv3
```

Совместимый shim — `radio_ambientv3.py` в checkout Ouroboros. Он сохраняет
существующий интерфейс `render_track(preset, out_path)`, MP3-имена `trk-*`,
sidecar schema v2, priority revisions и память радио.

AmbientGen хранит FLAC, manifest и novelty history под `/var/lib/ambientv3`.
Проигрывание выбранного трека записывается в history только после выбора
станцией. Все тяжёлые subprocess получают лимит в два CPU-потока; render lock
не допускает параллельных генераций.

## Проверка после развёртывания

```bash
systemctl status rain-radio-upstream rain-radio-edge rain-radio-regen.timer
systemctl is-enabled nordlys.service        # должно быть disabled
ss -ltnp | grep -E ':(8768|8788)\b'
curl -s http://127.0.0.1:8768/next-track
curl -s http://127.0.0.1:8768/listener-status
```

Для голосового E2E сначала нужен heartbeat реального/тестового слушателя, затем
loopback `POST /say`. Публичный edge никогда не проксирует `/say`.

