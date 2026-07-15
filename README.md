# AmbientGen v2

Детерминированное headless-демо для генерации оригинального ambient / space music / restrained psybient на CPU. Внешний агент задаёт только безопасный композиционный JSON; Python строит полный план, Csound синтезирует звук, FFmpeg выполняет двухпроходную loudness-нормализацию и технический QA.

Проект не использует сеть, GPU, нейросетевые модели, внешние семплы, reference audio или плагины. Одновременно допускается только один render. Целевой сервер: 2 vCPU, 4 ГБ RAM.

## Быстрый запуск

Нужны Python 3.11+, Csound, FFmpeg и ffprobe.

~~~bash
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/ambientgen doctor --output-root ./var
~~~

Без установки package:

~~~bash
PYTHONPATH=src python3 -m ambientgen doctor --output-root ./var
~~~

Проверка и рендер одного blueprint:

~~~bash
PYTHONPATH=src python3 -m ambientgen validate \
  --config presets/demo_melodic_orbit.json

PYTHONPATH=src python3 -m ambientgen evaluate \
  --config presets/demo_melodic_orbit.json \
  --output-root ./var

PYTHONPATH=src python3 -m ambientgen generate \
  --config presets/demo_melodic_orbit.json \
  --output-root ./var \
  --enforce-novelty
~~~

Готовый результат публикуется только после QA:

~~~text
var/
  lock/render.lock
  work/
  failed/
  ready/<track_id>/
    track.flac
    config.json
    plan.json
    render.csd
    manifest.json
~~~

## Три демонстрационных трека

~~~bash
make demo
~~~

Команда последовательно, без параллельного синтеза:

1. оценивает novelty каждого blueprint;
2. создаёт канонический stereo FLAC 48 kHz;
3. проверяет loudness, true peak, duration, decoding, внутреннюю тишину и stereo side signal;
4. экспортирует MP3 160 kbit/s в demo_tracks/;
5. записывает demo_tracks/manifest.json с хэшами и creative signatures.

Три идеи различаются формой, ладом/тоникой, гармоническим маршрутом, мотивом, pulse family, палитрой и signature event:

- Quiet Meridian — мелодический orbit_return, D dorian, asymmetric pulse, warm_glass;
- Breathing Canopy — beatless harmonic_cloud, A lydian, breathing_air, texture exposure;
- Signal Tides — two_waves, G aeolian, Euclidean 5/13, distant_signal, pulse dissolve.

## Единое радио Rain

Версия 0.3 добавляет production-адаптер к существующему Rain Radio. AmbientGen
становится единственным музыкальным backend, а проверенные транспортные
контракты станции остаются прежними: `/next-track`, MP3-пул, priority intent,
`radio_set_mood`, listener presence и добровольный `radio_say` поверх музыки.

`src/ambientgen/radio.py` переводит пять mood-осей Rain в полноценный v2
blueprint. Изменяются форма и секции, BPM/лад, гармония, пульс, палитра,
мелодическая плотность и signature event. Расширенный `radio_melody` может
задать high-level направление или полный строгий `composition.v2` blueprint.

Новый self-contained интерфейс находится в `web/radio.html`: минималистичная
Nord-палитра, адаптивный player, текущая композиция и настроение, listener
heartbeat, голосовой feed с ducking. Внешних JS/CSS/font-зависимостей нет.

Systemd drop-in и операторское описание:

- `deploy/systemd/rain-radio-regen-ambientv3.conf`;
- `deploy/systemd/rain-radio-upstream-ambientv3.conf`;
- [docs/rain-radio-agent-ru.md](docs/rain-radio-agent-ru.md).

## CLI

Каждая команда печатает в stdout ровно один JSON-объект. Логи subprocess сохраняются в work/failed, а exit code проверяется вместе со status.

~~~bash
ambientgen context --output-root ./var --limit 24 --source auto
ambientgen evaluate --config candidate.json --output-root ./var
ambientgen generate --config candidate.json --output-root ./var --enforce-novelty
ambientgen history record \
  --manifest ./var/ready/<track_id>/manifest.json \
  --output-root ./var
~~~

Основные exit codes: 0 success, 2 invalid config, 3 dependency, 4 compose, 5 render, 6 normalize, 7 QA, 8 resource, 9 busy, 10 publish, 11 novelty reject.

history record вызывается только после фактического проигрывания, а не сразу после генерации.

## JSON-контракт

- v1: [schemas/composition.schema.json](schemas/composition.schema.json)
- v2: [schemas/composition.v2.schema.json](schemas/composition.v2.schema.json)
- подробный guide: [docs/agent-user-guide-ru.md](docs/agent-user-guide-ru.md)

title и editorial_note являются metadata и не меняют track_id или plan. Неизвестные поля, NaN/Infinity, shell-команды, Csound-код, URL, пути к семплам и произвольные DSP-выражения не принимаются.

## Тесты и benchmark

~~~bash
make test
make smoke
make benchmark
~~~

Integration render отдельно:

~~~bash
PYTHONPATH=src pytest -q -m integration
~~~

## Docker

~~~bash
docker build -t ambient-radio-demo .
docker run --rm \
  --cpus=1.5 \
  --memory=2g \
  --pids-limit=128 \
  --network=none \
  -v "$PWD/presets:/app/presets:ro" \
  -v "$PWD/var:/app/var" \
  ambient-radio-demo generate \
  --config /app/presets/demo_melodic_orbit.json \
  --output-root /app/var
~~~

## Ограничения

Стриминг/очередь радио, HTTP API, MIDI, voice cloning и внешние плагины не реализованы. Bit-identical PCM гарантируется только при одинаковых версиях Csound/FFmpeg, ОС и архитектуре; plan при одинаковом JSON и seed детерминирован межплатформенно.
