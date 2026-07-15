# Техническая спецификация: `ambient-radio-demo`

**Версия:** 1.0  
**Статус:** готово к реализации кодинг-агентом  
**Целевой сервер:** Linux, 2 vCPU, 4 ГБ RAM, без GPU  
**Основной стек:** Python 3.11+ → Csound offline render → FFmpeg normalization/QA  
**Назначение:** генерация оригинальных инструментальных ambient/psybient-композиций для дальнейшей постановки в очередь онлайн-радио.

---

## 0. Инструкция кодинг-агенту

Реализовать полностью работающее демонстрационное приложение согласно этой спецификации. Не заменять Csound другим синтезатором. Не добавлять нейросетевую генерацию, веб-интерфейс, стриминг или внешние семплы. Не запрашивать дополнительные продуктовые решения: спорные детали трактовать в пользу минимального, детерминированного и надёжного MVP.

Приоритеты реализации:

1. Корректность и воспроизводимость.
2. Безопасный headless-запуск автономным агентом.
3. Работа в пределах 2 vCPU / 4 ГБ RAM.
4. Приемлемый музыкальный результат без копирования конкретных существующих композиций.
5. Диагностируемость: все стадии должны оставлять машиночитаемый отчёт.

Запрещено:

- принимать от внешнего агента Csound-код, shell-команды, пути к произвольным файлам или URL;
- использовать `shell=True`;
- загружать данные из сети во время генерации;
- использовать чужие аудиосемплы;
- включать имена исполнителей или названия референсных треков в пресеты, метаданные и промпты;
- запускать более одного рендера одновременно;
- считать трек готовым до нормализации и прохождения QA.

---

## 1. Цель демо

Создать CLI-приложение `ambientgen`, которое принимает ограниченный JSON с высокоуровневыми музыкальными параметрами, детерминированно строит композиционный план, синтезирует стереотрек в Csound, нормализует его через FFmpeg и атомарно публикует готовый FLAC-файл вместе с манифестом.

### Основной пользовательский сценарий

```bash
ambientgen generate \
  --config presets/cosmic_pulse.json \
  --output-root ./var
```

Успешный вызов должен:

1. проверить конфигурацию и зависимости;
2. вычислить стабильный `track_id`;
3. создать детерминированный `plan.json`;
4. создать самодостаточный `render.csd`;
5. отрендерить временный 32-bit float WAV;
6. выполнить двухпроходную loudness-нормализацию;
7. проверить длительность, формат, громкость, true peak и отсутствие декодирующих ошибок;
8. опубликовать результат в `var/ready/<track_id>/`;
9. вывести в stdout ровно один итоговый JSON-объект.

Пример stdout:

```json
{
  "status": "ready",
  "track_id": "ar1-184773-6d31f8e24a",
  "audio_path": "/absolute/path/var/ready/ar1-184773-6d31f8e24a/track.flac",
  "manifest_path": "/absolute/path/var/ready/ar1-184773-6d31f8e24a/manifest.json"
}
```

Все обычные логи должны идти в stderr. Никаких progress-bar в stdout.

---

## 2. Границы MVP

### Входит в MVP

- два музыкальных профиля: `cosmic_pulse` и `organic_space`;
- полностью синтетический звук без внешних аудиофайлов;
- детерминированная генерация по `seed`;
- длительность 30–600 секунд;
- stereo, 48 kHz;
- Csound orchestra со слоями drone, pad, pulse, shimmer, sparse percussion и texture;
- общий delay/reverb/master bus;
- двухпроходная нормализация FFmpeg;
- финальный FLAC и JSON-манифест;
- CLI-команды `doctor`, `validate`, `generate`;
- lock от параллельных рендеров;
- unit-, integration- и smoke-тесты;
- Dockerfile и инструкции нативного запуска.

### Не входит в MVP

- Icecast, Liquidsoap и собственно трансляция;
- планировщик радио и очередь воспроизведения;
- LLM, преобразующий текстовый запрос в JSON;
- HTTP API, web UI, Telegram/Discord-бот;
- обучение моделей, MusicGen и любые diffusion/audio ML-модели;
- импорт MIDI;
- внешние SoundFont, VST, LADSPA/LV2-плагины;
- внешние семплы и полевые записи;
- генерация обложек;
- автоматическая публикация в интернет.

Результат MVP должен быть пригоден для последующей интеграции: радио-система сможет безопасно читать только каталоги `var/ready/*/`.

---

## 3. Архитектурное решение

### 3.1. Общая схема

```text
composition.json
       │
       ▼
strict validation
       │
       ▼
Python deterministic composer
       │
       ├── plan.json
       └── render.csd
               │
               ▼
        Csound subprocess
               │
               ▼
        premaster.float.wav
               │
               ▼
       FFmpeg pass 1 analysis
               │
               ▼
       FFmpeg pass 2 normalize
               │
               ▼
             track.flac
               │
               ▼
          ffprobe + QA
               │
               ▼
        atomic publish to ready/
```

### 3.2. Способ интеграции с Csound

В MVP Python должен генерировать единый `.csd` и запускать системный бинарник `csound` через `subprocess.run()`/`subprocess.Popen()` со списком аргументов и `shell=False`.

Не использовать `ctcsound` или `libcsound` в первой версии. Причины данного ограничения:

- проще изолировать процесс и применять таймаут;
- проще получить exit code, stderr и максимальный RSS дочернего процесса;
- нет зависимости Python-пакета от конкретного ABI установленной `libcsound`;
- сохранённый `.csd` является полностью воспроизводимым диагностическим артефактом.

Архитектура должна позволять позже добавить второй renderer backend, но реализовывать его сейчас не требуется.

### 3.3. Runtime-зависимости

Обязательные внешние программы:

- `python >= 3.11`;
- `csound` с поддержкой используемых стандартных opcodes;
- `ffmpeg` с фильтром `loudnorm`;
- `ffprobe`.

Python runtime-код должен по возможности использовать только standard library. Допустимые dev-зависимости:

- `pytest`;
- `ruff`;
- `mypy`.

JSON Schema поставляется как контракт, но runtime-валидатор допускается реализовать вручную без пакета `jsonschema`.

---

## 4. Нефункциональные требования

### 4.1. Ресурсы

- Одновременно выполняется не более одного рендера.
- Целевой peak RSS всего процесса генерации: не более 1.5 ГБ.
- Жёсткий предел для контейнера: 2 ГБ RAM.
- В контейнере использовать не более 1.5 CPU; нативный процесс по возможности запускать с `nice=10`.
- Для 180-секундного трека целевое время полного pipeline — не более 6 минут на 2 vCPU. Это целевой benchmark, а не предположение о конкретном VPS.
- Для 60-секундного smoke-трека полный pipeline обязан завершаться не более чем за 180 секунд на целевой машине.
- Не использовать multiprocessing и не создавать render worker pool.

### 4.2. Диск

До начала рендера проверять доступное место:

```text
required_bytes = duration_s × 48000 × 2 channels × 4 bytes × 1.6 + 100 MiB
```

Если места недостаточно, завершаться до запуска Csound.

По умолчанию после успешной публикации удалять `premaster.float.wav`. При `--keep-work` сохранять все промежуточные файлы.

### 4.3. Надёжность

- Все записи в `ready/` только через атомарный `os.replace()`/rename в пределах одного filesystem.
- Незавершённые результаты никогда не должны появляться в `ready/`.
- Повторный вызов с тем же звуковым конфигом должен быть идемпотентным: вернуть существующий результат, если он прошёл QA и его хэши совпадают.
- При `--force` разрешён повторный рендер в новый временный каталог с последующей атомарной заменой.
- Любой дочерний процесс должен иметь timeout.
- На SIGTERM/SIGINT завершить дочерний процесс, оставить диагностический failure manifest и освободить lock.

### 4.4. Детерминизм

- Вся композиционная случайность создаётся только через локальный `random.Random(seed)`.
- Запрещено использовать глобальный `random` без явного объекта RNG.
- Если внутри Csound нужны random opcodes, глобальная Csound seed должна быть задана из входного `seed` до запуска инструментов.
- `plan.json` для одинакового канонического конфига обязан быть byte-identical.
- Bit-identical audio требуется только на той же версии контейнера, архитектуре и версиях Csound/FFmpeg. Межплатформенная идентичность PCM не является критерием MVP.

---

## 5. Контракт входного JSON

### 5.1. Поля

```json
{
  "schema_version": 1,
  "seed": 184773,
  "title": "Orbital Drift 184773",
  "duration_s": 180,
  "profile": "cosmic_pulse",
  "bpm": 72,
  "root_midi": 50,
  "mode": "dorian",
  "controls": {
    "density": 0.38,
    "brightness": 0.34,
    "motion": 0.42,
    "pulse": 0.48,
    "percussion": 0.12,
    "space": 0.82
  },
  "master": {
    "target_lufs": -18.0,
    "true_peak_dbtp": -1.5,
    "target_lra_lu": 11.0
  }
}
```

### 5.2. Строгие ограничения

| Поле | Тип | Ограничение |
|---|---|---|
| `schema_version` | integer | только `1` |
| `seed` | integer | `0..2147483647` |
| `title` | string | 1–80 символов; только для metadata, никогда не использовать в путях |
| `duration_s` | integer | `30..600` |
| `profile` | enum | `cosmic_pulse`, `organic_space` |
| `bpm` | integer | `56..84` |
| `root_midi` | integer | `36..59` |
| `mode` | enum | `dorian`, `aeolian`, `lydian` |
| все `controls.*` | number | конечное число `0.0..1.0` |
| `target_lufs` | number | `-22.0..-14.0` |
| `true_peak_dbtp` | number | `-3.0..-1.0` |
| `target_lra_lu` | number | `7.0..20.0` |

Неизвестные поля запрещены на любом уровне. `NaN`, `Infinity`, строки вместо чисел и bool вместо integer должны отклоняться.

Максимальный размер входного JSON: 64 KiB.

### 5.3. Полная JSON Schema

Репозиторий должен содержать файл `schemas/composition.schema.json` со следующим контрактом:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "urn:ambientgen:composition:v1",
  "title": "AmbientGen Composition v1",
  "type": "object",
  "additionalProperties": false,
  "required": [
    "schema_version",
    "seed",
    "duration_s",
    "profile",
    "bpm",
    "root_midi",
    "mode",
    "controls",
    "master"
  ],
  "properties": {
    "schema_version": {"const": 1},
    "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647},
    "title": {"type": "string", "minLength": 1, "maxLength": 80},
    "duration_s": {"type": "integer", "minimum": 30, "maximum": 600},
    "profile": {"enum": ["cosmic_pulse", "organic_space"]},
    "bpm": {"type": "integer", "minimum": 56, "maximum": 84},
    "root_midi": {"type": "integer", "minimum": 36, "maximum": 59},
    "mode": {"enum": ["dorian", "aeolian", "lydian"]},
    "controls": {
      "type": "object",
      "additionalProperties": false,
      "required": ["density", "brightness", "motion", "pulse", "percussion", "space"],
      "properties": {
        "density": {"type": "number", "minimum": 0, "maximum": 1},
        "brightness": {"type": "number", "minimum": 0, "maximum": 1},
        "motion": {"type": "number", "minimum": 0, "maximum": 1},
        "pulse": {"type": "number", "minimum": 0, "maximum": 1},
        "percussion": {"type": "number", "minimum": 0, "maximum": 1},
        "space": {"type": "number", "minimum": 0, "maximum": 1}
      }
    },
    "master": {
      "type": "object",
      "additionalProperties": false,
      "required": ["target_lufs", "true_peak_dbtp", "target_lra_lu"],
      "properties": {
        "target_lufs": {"type": "number", "minimum": -22, "maximum": -14},
        "true_peak_dbtp": {"type": "number", "minimum": -3, "maximum": -1},
        "target_lra_lu": {"type": "number", "minimum": 7, "maximum": 20}
      }
    }
  }
}
```

### 5.4. Семантические правила

Помимо схемы:

- `organic_space` должен принудительно ограничивать эффективный `pulse <= 0.25` и `percussion <= 0.10`; вход не отклонять, а применять clamp с warning в манифесте.
- `cosmic_pulse` допускает весь диапазон, но эффективная percussion density всё равно должна оставаться разреженной.
- `lydian` при `brightness < 0.2` допустим, но записать warning о потенциально слабой различимости профиля.
- `title`, если отсутствует, формируется как `Ambient <seed>`.
- Не использовать `title` при вычислении звукового плана: изменение только названия не должно менять PCM.

---

## 6. Идентификаторы, канонизация и идемпотентность

### 6.1. Канонический звуковой конфиг

Для хэша исключить `title`. Эффективные clamp-значения включить. Сериализовать через:

```python
json.dumps(
    effective_audio_config,
    sort_keys=True,
    separators=(",", ":"),
    ensure_ascii=False,
    allow_nan=False,
)
```

### 6.2. Идентификатор

```text
config_hash = sha256(canonical_audio_config_utf8).hexdigest()
track_id = "ar1-<seed>-<first_10_hex_of_config_hash>"
```

Пример:

```text
ar1-184773-6d31f8e24a
```

### 6.3. Хэши

Сохранять:

- `config_sha256` — канонический эффективный звуковой конфиг;
- `plan_sha256` — канонический `plan.json`;
- `csd_sha256`;
- `audio_sha256` — байты финального FLAC;
- при `--keep-work`: `premaster_sha256`.

---

## 7. Формат внутреннего `plan.json`

`plan.json` является полностью развёрнутой партитурой и не содержит исполняемого кода.

Минимальная структура:

```json
{
  "schema_version": 1,
  "track_id": "ar1-184773-6d31f8e24a",
  "seed": 184773,
  "duration_s": 180.0,
  "content_end_s": 168.0,
  "sample_rate": 48000,
  "tempo": {
    "bpm": 72,
    "beat_s": 0.8333333333,
    "bar_s": 3.3333333333,
    "time_signature": [4, 4]
  },
  "key": {
    "root_midi": 50,
    "mode": "dorian",
    "scale_intervals": [0, 2, 3, 5, 7, 9, 10]
  },
  "sections": [
    {"name": "intro", "start_s": 0.0, "end_s": 33.333333, "energy": 0.15},
    {"name": "develop", "start_s": 33.333333, "end_s": 93.333333, "energy": 0.45},
    {"name": "peak", "start_s": 93.333333, "end_s": 140.0, "energy": 0.75},
    {"name": "outro", "start_s": 140.0, "end_s": 180.0, "energy": 0.20}
  ],
  "events": [
    {
      "instrument": "drone",
      "start_s": 0.0,
      "duration_s": 180.0,
      "params": {
        "midi": 38,
        "amp": 0.09,
        "pan": 0.45,
        "brightness": 0.3,
        "reverb_send": 0.72,
        "variant": 0
      }
    }
  ]
}
```

Требования:

- события сортировать по `(start_s, instrument_order, stable_index)`;
- все числа перед сериализацией округлять до 6 знаков после запятой, кроме `beat_s`/`bar_s`, где допускается 10;
- запрещены `NaN` и бесконечности;
- каждое событие полностью помещается в `0..duration_s`, кроме внутренних release-хвостов, которые также должны быть обрезаны общей длительностью master instrument;
- все MIDI-ноты в диапазоне `24..96`;
- все высоты, кроме намеренного detune внутри Csound, принадлежат выбранной гамме;
- никакие строки из входного JSON не вставляются в Csound score.

---

## 8. Музыкальная модель

### 8.1. Общий характер

Демо должно создавать медленную оригинальную инструментальную музыку на пересечении ambient, space music и restrained psybient:

- длинные развивающиеся тембры;
- педальный бас/дрон;
- открытые аккорды с `sus2`, `add9`, квартами и квинтами;
- низкая ритмическая плотность;
- мягкий секвенсорный пульс;
- редкие высокие FM-обертоны;
- очень разреженная перкуссия;
- длинное пространственное послезвучие;
- отсутствие куплетно-припевной формы и ярко выраженной ведущей мелодии.

Музыка должна быть стилистически родственна заявленному направлению, но не воспроизводить мелодии, партии, семплы или структуру конкретных существующих треков.

### 8.2. Лады

```python
SCALES = {
    "dorian":  [0, 2, 3, 5, 7, 9, 10],
    "aeolian": [0, 2, 3, 5, 7, 8, 10],
    "lydian":  [0, 2, 4, 6, 7, 9, 11],
}

def midi_to_hz(midi: int) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))
```

### 8.3. Форма

Использовать четыре секции:

| Секция | Номинальная доля | Назначение |
|---|---:|---|
| intro | 0–20% | drone, texture, первый pad; почти без pulse |
| develop | 20–55% | появление pulse и редких shimmer-событий |
| peak | 55–82% | максимальная, но всё ещё умеренная плотность |
| outro | 82–100% | выключение pulse/percussion, растворение pad |

Границы секций привязать к ближайшей границе четырёх тактов. Минимальная длина любой секции — четыре такта. При коротком треке приоритет имеет корректный порядок секций, а не точные проценты.

`content_end_s`:

```text
tail_s = clamp(duration_s × 0.08, 6, 15)
content_end_s = duration_s - tail_s
```

После `content_end_s` не создавать новых нот, но master/reverb продолжаются до `duration_s`.

### 8.4. Энергетические кривые профилей

Базовые энергии секций:

```python
PROFILE_ENERGY = {
    "cosmic_pulse": [0.15, 0.45, 0.75, 0.22],
    "organic_space": [0.18, 0.32, 0.48, 0.16],
}
```

Эффективная энергия секции:

```text
section_energy = clamp(
    base_energy × (0.65 + 0.7 × controls.density),
    0.05,
    0.95
)
```

### 8.5. Гармония

Гармонический блок должен длиться 4, 6, 8 или 12 тактов.

Выбор длины:

```text
raw_bars = 12 - 8 × motion
harmonic_block_bars = nearest(raw_bars, [4, 6, 8, 12])
```

Пулы степеней:

```python
PROGRESSIONS = {
    "cosmic_pulse": [
        [0, 6, 3, 0],
        [0, 3, 6, 4],
        [0, 5, 3, 6]
    ],
    "organic_space": [
        [0, 3, 1, 6],
        [0, 4, 1, 3],
        [0, 6, 4, 1]
    ]
}
```

Для каждого корня строить открытый аккорд из scale degrees:

```text
[d, d+2, d+4, d+8]
```

Правила voice leading:

- pad-голоса: MIDI `48..84`;
- между соседними блоками каждый голос перемещать к ближайшей допустимой ноте;
- максимальный скачок одного pad-голоса: 7 полутонов;
- бас/дрон сохраняет tonic pedal минимум в 70% блоков;
- не использовать функциональную V–I каденцию как обязательную кульминацию;
- не повторять одну и ту же четырёхблочную последовательность два раза подряд без вариации voicing.

### 8.6. Слои

#### Drone

Всегда активен. Минимум два события:

- tonic на одну октаву ниже `root_midi`;
- fifth или octave с меньшей амплитудой.

Параметры:

- attack: `8..24 s`;
- release: `10..30 s`;
- амплитуда одного голоса: `0.035..0.10`;
- detune внутри инструмента: примерно `-7`, `0`, `+5` cents;
- cutoff: `350..1400 Hz`, зависит от brightness;
- slow modulation: период `12..50 s`;
- reverb send: `0.55..0.9`.

#### Pad

На каждый гармонический блок создать 3 или 4 голоса.

- 4-й голос включать при `density >= 0.55`;
- attack: `5..18 s`;
- release: `8..24 s`;
- overlap между соседними блоками: `2..8 s`;
- cutoff base:

```text
700 + 3500 × brightness
```

- каждый голос получает небольшой стабильный pan offset;
- суммарная dry amplitude одного аккорда не выше `0.22`.

#### Pulse

Низкорегистровый восьмишаговый мотив, запускаемый на сетке восьмых нот.

Генерация мотива:

- длина: 8 шагов;
- 2–5 активных scale degrees;
- первый активный шаг преимущественно tonic или fifth;
- веса переходов по scale degree: `0:4, +1:3, -1:3, +2:1, -2:1`;
- запрещены более трёх одинаковых нот подряд;
- скачок более 7 полутонов исправлять переносом на октаву;
- регистр `root_midi-12 .. root_midi+7`.

Вероятность события на шаге:

```text
p = clamp(0.08 + 0.72 × pulse × section_energy, 0, 0.72)
```

Для `organic_space` дополнительно умножить `p` на `0.35`.

Новые pulse-события запрещены в первых 12% трека и после `content_end_s`.

#### Shimmer

Редкие высокие FM/колокольные события.

Интенсивность:

```text
events_per_minute = 0.8 + 5.0 × density × motion
```

Для `organic_space` умножить на `1.2`; для `cosmic_pulse` оставить без изменения.

- планировать интервалы детерминированно через `rng.expovariate(rate_per_second)`;
- регистр `root_midi+19 .. root_midi+43`;
- длительность `3..11 s`;
- FM index низкий/средний, без металлической резкости;
- пропускать события, попавшие слишком близко к уже существующему shimmer: минимум 2.5 s между атаками.

#### Sparse percussion

Два типа: `low_thump` и `air_tick`. Никаких snare/clap/hi-hat паттернов.

На каждую четверть в develop/peak:

```text
p_thump = percussion × section_energy × 0.12
p_tick  = percussion × section_energy × 0.18
```

- `low_thump` преимущественно на первой доле такта;
- `air_tick` может быть на слабой доле;
- максимум 3 percussion-события на такт;
- в `organic_space` максимум 1 событие на 2 такта;
- последние 15% трека — без перкуссии.

#### Texture

Непрерывный очень тихий слой фильтрованного pink noise.

- амплитуда примерно `0.002..0.012` до master;
- high-pass `40..100 Hz`;
- low-pass `3500..11000 Hz`;
- медленная амплитудная и панорамная модуляция;
- уровень должен быть слышен только как фон, а не как явный шум/«винил».

### 8.7. Маппинг controls

| Control | Влияние |
|---|---|
| `density` | число pad-голосов, частота shimmer, общая event density |
| `brightness` | cutoff, доля верхних обертонов, уровень shimmer |
| `motion` | скорость тембровой модуляции и частота смены гармонии |
| `pulse` | вероятность восьмых нот и громкость pulse-слоя |
| `percussion` | вероятность sparse percussion, но не её жанровый характер |
| `space` | reverb send, feedback/decay и уровень delay |

Все вычисленные параметры обязательно clamp-ить в безопасные диапазоны.

---

## 9. Csound orchestra

### 9.1. Общие параметры

```csound
sr = 48000
ksmps = 64
nchnls = 2
0dbfs = 1
```

Csound должен писать `premaster.float.wav` как 32-bit float WAV, чтобы пики выше 0 dBFS не обрезались до стадии нормализации.

Запускать примерно так, но только через список аргументов:

```text
csound -d -m0 -W -f -o <premaster_path> <render_csd_path>
```

Фактический набор flags проверить smoke-тестом на поддерживаемой версии Csound. Не размещать пользовательские пути в `<CsOptions>`; output path передавать аргументом subprocess.

### 9.2. Допустимые opcodes

Использовать только стандартные opcodes, присутствующие в обычной установке Csound. Предпочтительный набор:

- генераторы: `vco2`, `oscili`, `foscil`, `pinker`/`pinkish`, `rand`;
- envelope/modulation: `linseg`, `expseg`, `cosseg`, `linen`, `rspline`, `portk`;
- filters: `butlp`, `buthp`, `butbp`, `dcblock2`;
- stereo: `pan2`;
- space: `reverbsc`, `vdelay3` либо стандартная delay-line группа;
- output: `outs`.

Не использовать сторонние opcode plugins.

### 9.3. Номера инструментов и p-fields

#### `instr 10` — Drone

```text
p2 start_s
p3 duration_s
p4 amp
p5 frequency_hz
p6 pan_0_1
p7 brightness_0_1
p8 reverb_send_0_1
p9 variant_int
p10 attack_s
p11 release_s
```

Требования DSP:

- 2–3 band-limited oscillators с малым detune;
- мягкая low-pass фильтрация;
- очень медленный cutoff drift;
- equal-power pan;
- dry и reverb bus раздельно.

#### `instr 20` — Pad voice

```text
p2 start_s
p3 duration_s
p4 amp
p5 frequency_hz
p6 pan_0_1
p7 cutoff_hz
p8 reverb_send_0_1
p9 delay_send_0_1
p10 attack_s
p11 release_s
p12 timbre_variant_int
```

Требования DSP:

- три oscillator components, не идеально синхронные;
- основной тембр между triangle и softened saw;
- медленное изменение cutoff;
- без сильного resonance;
- envelope без щелчков.

#### `instr 30` — Pulse

```text
p2 start_s
p3 duration_s
p4 amp
p5 frequency_hz
p6 pan_0_1
p7 cutoff_hz
p8 reverb_send_0_1
p9 delay_send_0_1
p10 timbre_variant_int
```

Требования DSP:

- короткая мягкая атака;
- округлый low-pass tone;
- никаких ярких acid/resonant sweep;
- длительность ноты не должна создавать click при обрыве.

#### `instr 40` — Shimmer

```text
p2 start_s
p3 duration_s
p4 amp
p5 frequency_hz
p6 pan_0_1
p7 fm_index
p8 reverb_send_0_1
p9 delay_send_0_1
p10 attack_s
p11 release_s
```

Требования DSP:

- `foscil` или эквивалентный простой FM;
- carrier/modulator ratios выбирать из безопасного небольшого набора;
- high frequencies смягчать фильтром;
- длинный release;
- уровень ниже pad.

#### `instr 50` — Sparse percussion

```text
p2 start_s
p3 duration_s
p4 amp
p5 variant_int  ; 0=low_thump, 1=air_tick
p6 pan_0_1
p7 reverb_send_0_1
```

`low_thump`: sine drop + очень тихий filtered-noise transient.  
`air_tick`: короткий band-passed noise без резкой верхней середины.

#### `instr 60` — Texture

```text
p2 start_s
p3 duration_s
p4 amp
p5 pan_center_0_1
p6 highpass_hz
p7 lowpass_hz
p8 reverb_send_0_1
p9 motion_0_1
```

#### `instr 900` — FX/master

Запускается один раз с `p2=0`, `p3=duration_s`.

```text
p4 reverb_feedback
p5 reverb_cutoff_hz
p6 delay_time_s
p7 delay_feedback
p8 wet_mix
p9 master_gain
```

### 9.4. Global buses

Оркестр должен иметь отдельные stereo buses:

```text
gaDryL, gaDryR
gaRevL, gaRevR
gaDelayL, gaDelayR
```

Все source instruments добавляют сигнал в buses. `instr 900` выполняется после них, обрабатывает и в конце каждого k-cycle обнуляет buses.

Master chain:

1. dry sum;
2. stereo delay с умеренным feedback;
3. `reverbsc`;
4. суммирование dry/wet;
5. `dcblock2`;
6. very-low-frequency high-pass около 20–25 Hz;
7. мягкий safety saturation только как защита, без слышимого pumping;
8. `outs`.

Главное управление пиками выполняет FFmpeg, а не агрессивный Csound limiter.

### 9.5. Seed внутри Csound

В начале orchestra установить seed, выведенный из входного значения. Если конкретный opcode принимает собственный seed, передавать стабильный seed, вычисленный как hash от `(track_seed, instrument_name, event_index)`.

Нельзя использовать clock-based seed.

---

## 10. Генерация CSD

### 10.1. Шаблон

Хранить статический шаблон:

```text
src/ambientgen/resources/orchestra.csd.template
```

Разрешённые placeholders:

```text
__CSOUND_SEED__
__TRACK_DURATION__
__SCORE_EVENTS__
```

Не использовать Jinja2. Реализовать простой builder, который:

- проверяет наличие каждого placeholder ровно один раз;
- вставляет только внутренне сгенерированные числовые значения/score lines;
- после подстановки убеждается, что `__...__` placeholders не остались;
- завершает score строкой `e`;
- пишет UTF-8 с `\n` независимо от ОС.

### 10.2. Score lines

Каждый event переводится в `i`-строку по фиксированному mapping. Числа форматировать через `format(value, ".6f")`; integers — без decimal point.

Пример:

```text
i 10 0.000000 180.000000 0.070000 73.416192 0.420000 0.300000 0.760000 0 18.000000 24.000000
i 900 0.000000 180.000000 0.890000 8500.000000 0.625000 0.180000 0.620000 0.500000
```

Любое нечисловое значение является внутренней ошибкой composer и должно останавливать pipeline до запуска Csound.

---

## 11. Рендер и subprocess policy

### 11.1. Команда

Использовать:

```python
subprocess.run(
    args,
    shell=False,
    stdin=subprocess.DEVNULL,
    stdout=log_file,
    stderr=subprocess.STDOUT,
    timeout=render_timeout_s,
    check=False,
    env=sanitized_env,
)
```

Не передавать весь environment без необходимости. Сохранить минимум:

- `PATH`;
- `HOME` на выделенный временный каталог;
- `LANG=C.UTF-8`;
- `LC_ALL=C.UTF-8`.

### 11.2. Timeout

```text
render_timeout_s = max(120, duration_s × 3)
normalization_timeout_s = max(90, duration_s × 2)
qa_timeout_s = max(60, duration_s)
```

При timeout:

- корректно terminate;
- через 5 секунд kill, если процесс не завершился;
- записать `failure.json` с code `RENDER_TIMEOUT` или соответствующей стадией.

### 11.3. Process priority

На Linux попытаться запустить render child с `nice=10`. Если это невозможно, продолжить с warning; отсутствие permission не должно ломать генерацию.

### 11.4. Resource accounting

После каждого дочернего процесса записывать:

- wall-clock seconds;
- exit code;
- stderr/stdout log path;
- `ru_maxrss`, если доступно через `resource.getrusage(resource.RUSAGE_CHILDREN)`;
- размер выходного файла.

---

## 12. Нормализация FFmpeg

### 12.1. Цель

По умолчанию:

- integrated loudness: `-18 LUFS`;
- true peak: `-1.5 dBTP`;
- target LRA: `11 LU`;
- финальная частота: 48 kHz;
- stereo;
- FLAC compression level 5.

Использовать значения из `master` в разрешённых диапазонах.

### 12.2. Pass 1

Эквивалентная команда:

```bash
ffmpeg -hide_banner -nostdin -i premaster.float.wav \
  -af "loudnorm=I=-18:LRA=11:TP=-1.5:print_format=json" \
  -f null -
```

Парсер должен извлечь последний валидный JSON-блок, содержащий как минимум:

- `input_i`;
- `input_tp`;
- `input_lra`;
- `input_thresh`;
- `target_offset`.

Значения должны быть finite. `-inf`/`inf` — QA failure, обычно означающий тишину или некорректный файл.

### 12.3. Pass 2

Эквивалентный filter graph:

```text
loudnorm=
I=<target_i>:
LRA=<target_lra>:
TP=<target_tp>:
measured_I=<input_i>:
measured_LRA=<input_lra>:
measured_TP=<input_tp>:
measured_thresh=<input_thresh>:
offset=<target_offset>:
linear=true:
print_format=json,
aresample=48000
```

Output:

```bash
-c:a flac -compression_level 5 -ar 48000 -ac 2
```

Парсить второй отчёт и сохранять `normalization_type`. Если FFmpeg переключился с linear на dynamic:

- не считать это автоматическим failure;
- добавить warning `LOUDNORM_DYNAMIC_FALLBACK`;
- финальные loudness/true-peak всё равно должны пройти QA.

### 12.4. Сохранение динамики

Не использовать `dynaudnorm`, hard limiter или aggressive compressor в MVP. При систематическом dynamic fallback корректировать gain staging Csound, а не добавлять ещё один loudness processor.

---

## 13. QA финального аудио

### 13.1. Обязательные проверки

1. `ffmpeg -v error -i track.flac -f null -` завершается с кодом 0.
2. `ffprobe` подтверждает:
   - ровно 1 audio stream;
   - codec `flac`;
   - sample rate `48000`;
   - channels `2`;
   - duration в пределах `requested_duration ± 0.30 s`.
3. Повторный `loudnorm` analysis финального файла:
   - integrated loudness: target ± `0.8 LU`;
   - true peak: не выше `target_tp + 0.2 dB`;
   - LRA конечна.
4. Файл не пустой и больше 64 KiB.
5. Отсутствуют `NaN`/decode errors.
6. Нет цифровой/практически абсолютной тишины более 5 секунд в содержательной части трека. Проверять `silencedetect=noise=-75dB:d=5` и учитывать только интервалы внутри `5s .. content_end_s-2s`; хвост reverb не должен давать ложный failure.
7. Left/right не должны быть полностью идентичны. Проверка может быть реализована как анализ side signal; отсутствие достаточной side energy — warning, полная идентичность каналов — failure.

### 13.2. Предупреждения, не блокирующие публикацию

- `LOUDNORM_DYNAMIC_FALLBACK`;
- `LOW_STEREO_WIDTH`;
- `TARGET_RENDER_TIME_EXCEEDED`;
- `NICE_NOT_APPLIED`;
- `PROFILE_VALUE_CLAMPED`;
- `HIGH_PREMASTER_PEAK`;
- `LOW_PREMASTER_LOUDNESS`.

### 13.3. Блокирующие ошибки

- Csound/FFmpeg exit code != 0;
- timeout;
- invalid config;
- неfinite loudness values;
- final true peak выше допуска;
- loudness вне допуска;
- неверная длительность, channels или sample rate;
- decode error;
- длительная внутренняя абсолютная тишина;
- идентичные stereo channels;
- missing output.

---

## 14. Каталоги и атомарная публикация

### 14.1. Layout runtime

```text
var/
  lock/
    render.lock
  work/
    <track_id>.<pid>.<random>/
      input.original.json
      input.effective.json
      plan.json
      render.csd
      csound.log
      premaster.float.wav
      ffmpeg-pass1.log
      ffmpeg-pass2.log
      qa.log
      partial-manifest.json
  ready/
    <track_id>/
      track.flac
      config.json
      plan.json
      render.csd
      manifest.json
  failed/
    <track_id>-<utc_timestamp>/
      failure.json
      ...diagnostic files...
```

### 14.2. Публикация

1. Создать work dir в `var/work` через `tempfile.mkdtemp()`.
2. Выполнить весь pipeline.
3. Создать staging dir `var/ready/.<track_id>.staging.<pid>`.
4. Скопировать/переместить только готовые артефакты.
5. `fsync` файлов манифеста и каталога, где это практично.
6. Атомарно переименовать staging в `var/ready/<track_id>`.
7. Только после этого вывести `status=ready`.

Если `ready/<track_id>` уже существует:

- проверить manifest, config hash и audio hash;
- если всё валидно и нет `--force`, вернуть существующий результат;
- при `--force` сначала полностью подготовить и проверить staging; затем переименовать прежний ready-каталог в `failed/replaced-...` и одним rename опубликовать staging. В каноническом path возможен очень короткий период отсутствия, но частичный результат там появляться не должен; `--force` запрещено применять к треку, который прямо сейчас проигрывается;
- если manifest повреждён, переместить каталог в `failed/corrupt-...` и выполнить новый рендер.

---

## 15. Манифест

`manifest.json`:

```json
{
  "schema_version": 1,
  "status": "ready",
  "track_id": "ar1-184773-6d31f8e24a",
  "created_at_utc": "2026-07-12T12:00:00Z",
  "title": "Orbital Drift 184773",
  "seed": 184773,
  "profile": "cosmic_pulse",
  "hashes": {
    "config_sha256": "...",
    "plan_sha256": "...",
    "csd_sha256": "...",
    "audio_sha256": "..."
  },
  "audio": {
    "filename": "track.flac",
    "codec": "flac",
    "sample_rate": 48000,
    "channels": 2,
    "duration_s": 180.003,
    "integrated_lufs": -18.1,
    "true_peak_dbtp": -1.6,
    "lra_lu": 5.4,
    "size_bytes": 12345678
  },
  "render": {
    "csound_wall_s": 37.2,
    "normalize_wall_s": 8.4,
    "qa_wall_s": 2.1,
    "total_wall_s": 48.5,
    "max_child_rss_kib": 184320,
    "normalization_type": "linear"
  },
  "tool_versions": {
    "ambientgen": "0.1.0",
    "python": "3.11.x",
    "csound": "captured full version string",
    "ffmpeg": "captured first version line"
  },
  "warnings": []
}
```

`created_at_utc` не участвует в вычислении звукового id.

### Failure manifest

```json
{
  "schema_version": 1,
  "status": "error",
  "track_id": "ar1-184773-6d31f8e24a",
  "stage": "qa",
  "code": "LOUDNESS_OUT_OF_RANGE",
  "message": "Final integrated loudness -20.2 LUFS is outside target -18.0 ± 0.8",
  "created_at_utc": "2026-07-12T12:00:00Z",
  "diagnostics": {
    "log": "qa.log"
  }
}
```

Не включать stack trace в stdout. При `--debug` stack trace допустим в stderr и failure diagnostics.

---

## 16. CLI

### 16.1. `doctor`

```bash
ambientgen doctor --output-root ./var
```

Проверяет:

- наличие `csound`, `ffmpeg`, `ffprobe`;
- доступность `loudnorm`;
- возможность отрендерить встроенный 0.25-секундный Csound smoke CSD;
- writable output root;
- доступное место;
- захват version strings.

Успешный stdout:

```json
{"status":"ok","csound":true,"ffmpeg":true,"ffprobe":true,"loudnorm":true}
```

### 16.2. `validate`

```bash
ambientgen validate --config composition.json
```

Успешный stdout:

```json
{
  "status": "valid",
  "track_id": "ar1-184773-6d31f8e24a",
  "effective_config": {"...": "..."},
  "warnings": []
}
```

Команда ничего не рендерит.

### 16.3. `generate`

```bash
ambientgen generate \
  --config composition.json \
  --output-root ./var \
  [--keep-work] \
  [--keep-failed] \
  [--force] \
  [--debug]
```

### 16.4. Exit codes

| Code | Значение |
|---:|---|
| 0 | success |
| 2 | invalid config/CLI usage |
| 3 | missing or incompatible dependency |
| 4 | composition/CSD build failure |
| 5 | Csound render failure |
| 6 | normalization failure |
| 7 | QA failure |
| 8 | timeout/resource/disk failure |
| 9 | renderer busy/lock unavailable |
| 10 | publish/idempotency integrity failure |
| 70 | unexpected internal error |

На любой ветке stdout должен содержать ровно один JSON-объект с `status`.

---

## 17. Lock и конкуренция

Использовать advisory lock через `fcntl.flock()` на Linux:

```text
var/lock/render.lock
```

Поведение:

- `LOCK_EX | LOCK_NB`;
- если lock занят, немедленно завершить с exit code 9;
- stdout:

```json
{"status":"busy","code":"RENDERER_BUSY"}
```

Не ждать освобождения lock и не создавать внутреннюю очередь. Очередь будет обязанностью внешнего автономного агента/радио-планировщика.

---

## 18. Безопасность входа и subprocess

- Все пути формирует приложение, не входной JSON.
- `title` не участвует в именах файлов.
- Никакой interpolation в shell.
- Максимальный config file 64 KiB.
- Проверять, что config — обычный файл, а не directory.
- По возможности открывать с защитой от symlink (`O_NOFOLLOW`) либо проверять `resolve()` и ownership в документированном deployment mode.
- Work/output root создаётся заранее и не может быть `/`, `$HOME` или произвольным path из JSON.
- CSD score получает только валидированные внутренние числа.
- Environment дочерних процессов минимален.
- Network не используется.
- Логи не должны содержать секреты environment.
- Все файлы создавать с umask `027` либо более строгой.

---

## 19. Структура репозитория

```text
ambient-radio-demo/
  pyproject.toml
  README.md
  LICENSE
  Makefile
  Dockerfile
  .dockerignore
  .gitignore
  schemas/
    composition.schema.json
  presets/
    cosmic_pulse.json
    organic_space.json
  src/
    ambientgen/
      __init__.py
      __main__.py
      cli.py
      errors.py
      config.py
      canonical.py
      models.py
      theory.py
      composer.py
      score.py
      csd_builder.py
      renderer.py
      loudness.py
      qa.py
      manifest.py
      publisher.py
      locking.py
      process.py
      doctor.py
      resources/
        orchestra.csd.template
  tests/
    unit/
      test_config.py
      test_canonical.py
      test_theory.py
      test_composer.py
      test_score.py
      test_loudness_parser.py
      test_manifest.py
      test_security.py
    integration/
      test_doctor.py
      test_render_30s.py
      test_idempotency.py
      test_failure_publish.py
  scripts/
    smoke.sh
    benchmark.sh
```

### Модули

- `config.py`: parse, strict validation, effective clamping.
- `canonical.py`: canonical JSON, hashes, track id.
- `models.py`: frozen dataclasses/Enums.
- `theory.py`: scales, degrees, voicing, MIDI→Hz.
- `composer.py`: sections, harmony, events.
- `score.py`: event→Csound p-fields.
- `csd_builder.py`: template assembly and validation.
- `renderer.py`: Csound stage.
- `loudness.py`: FFmpeg pass 1/2 and JSON parsing.
- `qa.py`: ffprobe, final loudness, silence, stereo checks.
- `manifest.py`: ready/failure reports.
- `publisher.py`: staging and atomic rename.
- `locking.py`: `flock` context manager.
- `process.py`: common subprocess runner, timeout, logs, metrics.
- `doctor.py`: dependency checks and smoke render.

Не создавать «god object» pipeline на несколько сотен строк. Оркестрация допустима в отдельном `pipeline.py`, если это улучшает структуру.

---

## 20. Python API и модели

Использовать frozen dataclasses с type hints. Минимальные типы:

```python
@dataclass(frozen=True)
class Controls:
    density: float
    brightness: float
    motion: float
    pulse: float
    percussion: float
    space: float

@dataclass(frozen=True)
class MasterConfig:
    target_lufs: float
    true_peak_dbtp: float
    target_lra_lu: float

@dataclass(frozen=True)
class CompositionConfig:
    schema_version: int
    seed: int
    title: str
    duration_s: int
    profile: Profile
    bpm: int
    root_midi: int
    mode: Mode
    controls: Controls
    master: MasterConfig

@dataclass(frozen=True)
class Event:
    instrument: Instrument
    start_s: float
    duration_s: float
    params: Mapping[str, int | float]
```

Предпочтительно не хранить mutable dict внутри frozen-модели; допустимо определить отдельные dataclasses параметров для каждого инструмента. `Mapping` выше — минимальный контракт, не требование к внутренней реализации.

### Основная orchestration-функция

```python
def generate_track(
    config_path: Path,
    output_root: Path,
    *,
    keep_work: bool = False,
    keep_failed: bool = False,
    force: bool = False,
) -> GenerationResult:
    ...
```

Псевдокод:

```text
load and validate config
apply profile clamps
canonicalize effective audio config
compute track_id
acquire nonblocking renderer lock
if valid ready result exists and not force: return it
check dependencies and disk
create work dir
compose deterministic plan
validate plan invariants
write plan and CSD
run Csound
validate premaster exists and decodes
run loudnorm pass 1
run loudnorm pass 2 to FLAC
run final QA
build manifest and hashes
publish atomically
cleanup work according to flags
return ready result
```

---

## 21. Пресеты

### `presets/cosmic_pulse.json`

```json
{
  "schema_version": 1,
  "seed": 184773,
  "title": "Orbital Drift 184773",
  "duration_s": 180,
  "profile": "cosmic_pulse",
  "bpm": 72,
  "root_midi": 50,
  "mode": "dorian",
  "controls": {
    "density": 0.38,
    "brightness": 0.34,
    "motion": 0.42,
    "pulse": 0.48,
    "percussion": 0.12,
    "space": 0.82
  },
  "master": {
    "target_lufs": -18.0,
    "true_peak_dbtp": -1.5,
    "target_lra_lu": 11.0
  }
}
```

Ожидаемый характер: тёплый pedal drone, медленный muted pulse, минимум ударных, тёмные длинные pads.

### `presets/organic_space.json`

```json
{
  "schema_version": 1,
  "seed": 392011,
  "title": "Slow Canopy 392011",
  "duration_s": 180,
  "profile": "organic_space",
  "bpm": 64,
  "root_midi": 45,
  "mode": "lydian",
  "controls": {
    "density": 0.30,
    "brightness": 0.44,
    "motion": 0.22,
    "pulse": 0.08,
    "percussion": 0.02,
    "space": 0.91
  },
  "master": {
    "target_lufs": -19.0,
    "true_peak_dbtp": -1.5,
    "target_lra_lu": 12.0
  }
}
```

Ожидаемый характер: почти beatless, более прозрачные верхние голоса, редкие shimmer-события и очень длинное пространство.

---

## 22. Тесты

### 22.1. Unit tests

Обязательные тесты:

1. Валидный config принимается.
2. Неизвестное поле отклоняется.
3. Bool вместо integer отклоняется.
4. `NaN`/`Infinity` отклоняются.
5. Все boundary values проверены.
6. Profile clamps корректны и дают warning.
7. `title` не меняет `track_id` и plan.
8. Одинаковый config/seed даёт byte-identical `plan.json`.
9. Разный seed меняет как минимум harmony voicing, pulse motif или shimmer timing.
10. Все события находятся в границах трека.
11. Все pitch events принадлежат выбранной гамме.
12. Нет скачков pad voice > 7 semitones после voice-leading.
13. Последние `tail_s` не содержат новых note events.
14. Score formatter не допускает строковых p-fields.
15. CSD builder отклоняет неразрешённый/оставшийся placeholder.
16. Команды subprocess формируются как list и не содержат `shell=True`.
17. Loudnorm parser извлекает корректный последний JSON block.
18. Loudnorm parser отклоняет `-inf`.
19. Canonical serialization стабилен.
20. Publisher не создаёт `ready` до success.

### 22.2. Integration tests

Запускаются только при наличии Csound/FFmpeg либо внутри Docker.

1. `ambientgen doctor` проходит.
2. 30-секундный трек рендерится и проходит QA.
3. Второй запуск того же config идемпотентен и не вызывает Csound повторно.
4. `--force` выполняет новый pipeline и оставляет один корректный ready result.
5. Искусственный Csound failure не публикует `ready`.
6. Искусственный FFmpeg failure не публикует `ready`.
7. Занятый lock возвращает exit 9 и `status=busy`.
8. SIGTERM/timeout оставляет failure diagnostics.
9. Оба пресета рендерят 60-секундные варианты без QA failure.

### 22.3. Benchmark

`scripts/benchmark.sh`:

- создаёт 60- и 180-секундные временные configs;
- запускает через `/usr/bin/time -v`;
- сохраняет wall time и max RSS;
- не модифицирует presets;
- выдаёт nonzero только при превышении жёстких лимитов:
  - RSS > 1.5 ГБ;
  - 60-second pipeline > 180 s;
  - любой QA failure.

180-second target > 360 s должен быть warning в benchmark report, но не обязательный CI failure на неизвестном runner.

---

## 23. Docker

Dockerfile должен:

- использовать стабильный slim Linux base с Python 3.11+;
- устанавливать `csound`, `ffmpeg`, `ca-certificates` только если они нужны package manager;
- удалять package cache;
- создавать непривилегированного пользователя;
- устанавливать Python-проект;
- иметь `ENTRYPOINT ["ambientgen"]`;
- не включать аудиосемплы;
- не открывать network ports.

Пример запуска с ресурсными лимитами:

```bash
docker run --rm \
  --cpus=1.5 \
  --memory=2g \
  --pids-limit=128 \
  --network=none \
  -v "$PWD/presets:/app/presets:ro" \
  -v "$PWD/var:/app/var" \
  ambient-radio-demo:latest \
  generate --config /app/presets/cosmic_pulse.json --output-root /app/var
```

Сначала выполнить `doctor` в том же образе.

---

## 24. README

README должен содержать:

1. Краткое описание и границы MVP.
2. Нативную установку.
3. Docker build/run.
4. `doctor`, `validate`, `generate` примеры.
5. Описание входного JSON.
6. Описание каталогов `work`, `ready`, `failed`.
7. Как автономному агенту разбирать stdout и exit code.
8. Как слушать результат локально через `ffplay` или любой аудиоплеер.
9. Как запускать тесты и benchmark.
10. Указание, что проект не использует reference audio и не предназначен для копирования конкретных исполнителей.
11. Известные ограничения: качество зависит от orchestra design, streaming не реализован, межплатформенная bit-identical генерация не обещается.

---

## 25. Контракт для автономного агента

Внешний агент должен взаимодействовать только так:

1. Создать JSON по схеме.
2. Вызвать `ambientgen validate`.
3. Если valid — вызвать `ambientgen generate`.
4. Проверить exit code.
5. Распарсить единственный JSON из stdout.
6. Использовать `audio_path` только при `status == "ready"`.
7. При `status == "busy"` не считать это ошибкой композиции; решение о повторном запуске принимает внешний scheduler.
8. При `status == "error"` записать `code`, `stage`, `message`; не использовать файлы из `work/` или `failed/` в эфире.
9. Не изменять и не читать `render.csd` как источник доверенных команд.

Пример вызова из другого Python-процесса:

```python
result = subprocess.run(
    [
        "ambientgen",
        "generate",
        "--config",
        str(config_path),
        "--output-root",
        str(output_root),
    ],
    stdin=subprocess.DEVNULL,
    capture_output=True,
    text=True,
    timeout=2000,
    check=False,
)

payload = json.loads(result.stdout)
if result.returncode == 0 and payload.get("status") == "ready":
    enqueue(Path(payload["audio_path"]))
```

Этот фрагмент является примером интеграционного контракта, а не отдельной очередью радио.

---

## 26. Критерии приёмки

Демо считается принятым, когда выполнены все условия:

### Функциональные

- `doctor` успешно проходит в целевом Docker image.
- Оба пресета проходят `validate`.
- Оба пресета могут быть отрендерены минимум в 60-секундном варианте.
- Финальные файлы — stereo FLAC 48 kHz.
- Длительность в допуске.
- Loudness и true peak в допуске.
- Нет декодирующих ошибок и длительной внутренней абсолютной тишины.
- `plan.json`, `.csd` и manifest сохраняются.
- Повторный запуск идемпотентен.
- При любой ошибке нет ложного файла в `ready/`.

### Ресурсные

- 60-секундный pipeline на целевом сервере: не более 180 секунд.
- Peak RSS: не более 1.5 ГБ.
- Параллельный второй запуск получает `status=busy`.
- Docker с `--memory=2g --cpus=1.5 --network=none` успешно генерирует smoke track.

### Качественные

Прослушивание двумя людьми либо владельцем проекта должно подтвердить:

- нет clicks, цифрового clipping и резких обрывов;
- intro, развитие, peak и outro различимы;
- `cosmic_pulse` имеет мягкий пульс, но не превращается в lo-fi hip-hop;
- `organic_space` остаётся почти beatless;
- нет очевидной ведущей мелодии, похожей на существующий трек;
- треки разных seed различимы по гармонии, voicing, pulse и shimmer timing;
- трек не воспринимается как один короткий неизменный loop.

Субъективные замечания записать в `docs/listening-test.md`; они не заменяют автоматический QA.

---

## 27. Порядок реализации

Кодинг-агент должен двигаться в следующем порядке:

1. Инициализировать Python package, CLI и error model.
2. Реализовать strict config validation/canonicalization.
3. Реализовать theory и deterministic composer с unit tests.
4. Реализовать plan invariants и score formatter.
5. Создать минимальный Csound template: сначала drone + master.
6. Добавить pad, затем pulse, shimmer, percussion, texture.
7. Реализовать Csound subprocess runner и `doctor` smoke test.
8. Реализовать FFmpeg loudnorm pass 1/2.
9. Реализовать final QA.
10. Реализовать manifest, lock и atomic publisher.
11. Добавить presets, integration tests и benchmark.
12. Добавить Dockerfile и README.
13. Выполнить прослушивание обоих профилей и только после этого корректировать gain staging/timbre.

Не начинать с радио-стриминга и не оптимизировать архитектуру до прохождения 30-секундного end-to-end render.

---

## 28. Definition of Done

- Репозиторий собирается с нуля по README.
- `ruff` не сообщает ошибок.
- `mypy` проходит для `src/ambientgen` либо документированы минимальные точечные исключения.
- Все unit tests проходят без Csound.
- Все integration tests проходят в Docker image.
- `ambientgen doctor` возвращает `status=ok`.
- 60-секундные варианты двух presets проходят QA.
- 180-секундный `cosmic_pulse` создаётся на целевом 2 vCPU / 4 ГБ сервере без OOM.
- Выходное дерево содержит только полностью готовые `ready`-каталоги и диагностические `failed`-каталоги.
- Автономный агент может однозначно определить результат по exit code и одному JSON в stdout.
- Ни один runtime-компонент не требует сети, GPU или чужих аудиоматериалов.

