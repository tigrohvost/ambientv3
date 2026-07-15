# Техническая спецификация: `ambientgen` v2 — разнообразие, мелодия и управление агентом

**Версия документа:** 2.0  
**Дата:** 2026-07-13  
**Статус:** нормативная спецификация для реализации кодинг-агентом  
**Базовая реализация:** `ambient-radio-demo` / `ambientgen` v1  
**Целевой сервер:** Linux, 2 vCPU, 4 ГБ RAM, без GPU  
**Основной стек:** Python 3.11+ → Csound offline render → FFmpeg normalization/QA  
**Нормативная JSON Schema:** `composition.v2.schema.json`

---

## 0. Инструкция кодинг-агенту

Расширить существующий проект `ambientgen`, не переписывая рабочий pipeline рендера, нормализации, QA, блокировок и атомарной публикации. Версия 2 должна добавить композиционное разнообразие и управляемую мелодичность, сохранив:

- headless-режим;
- отсутствие сети, GPU, внешних моделей и чужих аудиоматериалов;
- детерминизм по входному JSON и `seed`;
- пределы 2 vCPU / 4 ГБ RAM;
- единственный JSON-объект в stdout;
- существующие гарантии безопасности subprocess;
- обратную совместимость с `schema_version: 1`.

Не принимать от внешнего агента Csound-код, частоты осцилляторов, shell-команды, пути к семплам, URL или произвольные списки сотен нот. Агент задаёт **композиционный blueprint**, а доверенный Python-composer создаёт полную партитуру и безопасные DSP-параметры.

При расхождении между текущим репозиторием и базовой спецификацией v1:

1. сохранить фактически работающий публичный CLI и существующие тесты;
2. применить изменения v2 только в явно перечисленных точках;
3. не менять PCM и `track_id` уже поддерживаемых конфигов v1;
4. документировать вынужденное отклонение в `docs/v2-implementation-notes.md`.

Не добавлять стриминг, HTTP API, LLM внутри `ambientgen`, внешние плагины, MIDI-import или нейросетевую генерацию.

---

## 1. Проблема и цель версии 2

Версия 1 варьирует параметры одной композиционной модели: четыре одинаковые секции, маленький пул прогрессий, один тип pulse и отсутствие ведущего тематического материала. Разные `seed` меняют детали, но большинство треков имеют сходную драматургию и тембровую идентичность.

Версия 2 должна обеспечить:

1. **Музыкальную память внутри трека:** мотив появляется, исчезает, изменяется и возвращается.
2. **Разные формы:** 3–7 секций и несколько типов драматургии вместо обязательного `intro → develop → peak → outro`.
3. **Разные гармонические маршруты и voicing.**
4. **Разные ритмические принципы**, а не только другой набор нот в восьмишаговом цикле.
5. **Согласованные тембровые палитры.**
6. **Одно характерное событие**, создающее индивидуальность композиции.
7. **Управление со стороны внешнего агента** через строгий JSON.
8. **Память между треками:** оценка сходства с недавним эфиром до аудиорендера.
9. **Сохранение жанровой рамки:** ambient / space music / restrained psybient, без превращения в постоянное соло, pop-структуру или lo-fi hip-hop.

---

## 2. Границы реализации

### 2.1. Входит в v2

- новый входной контракт `schema_version: 2`;
- сохранение полного пути v1;
- семь композиционных форм;
- секционные параметры и роли;
- гармонический граф;
- десять типов voicing;
- один основной мотив из 4–7 нот и его вариации;
- новый Csound-инструмент melody;
- девять pulse families;
- шесть тембровых палитр и ограниченные role overrides;
- один signature event на трек;
- plan-level музыкальный QA;
- `creative_signature`;
- оценка novelty относительно недавних треков;
- команды `context`, `evaluate`, `history record`;
- расширенный manifest;
- новые unit-, integration-, benchmark- и listening-тесты.

### 2.2. Не входит в v2

- генерация blueprint через встроенный LLM;
- свободный текст как источник DSP-команд;
- второй самостоятельный контрмотив;
- полифонический lead;
- смена размера такта;
- tempo automation;
- импорт/экспорт MIDI;
- внешние аудиосемплы;
- обучение модели вкуса;
- анализ чужих reference-аудио;
- автоматическое удаление треков из очереди радио;
- Icecast/Liquidsoap-интеграция.

---

## 3. Архитектура

```text
agent
  │
  ├── ambientgen context
  │         └── recent-history summary / cooldowns / contrast hints
  │
  ├── creates 3 candidate composition.v2 JSON files
  │
  ├── ambientgen evaluate candidate A/B/C
  │         ├── strict schema + semantic validation
  │         ├── deterministic plan generation
  │         ├── plan-level QA
  │         ├── creative_signature
  │         └── novelty score; no Csound/FFmpeg
  │
  └── ambientgen generate chosen.json --enforce-novelty
            ├── repeats the exact evaluation deterministically
            ├── creates plan.json v2
            ├── creates render.csd
            ├── Csound render
            ├── FFmpeg loudnorm
            ├── audio QA
            └── atomic ready publication + manifest v2
```

Разделение ответственности:

| Компонент | Ответственность |
|---|---|
| внешний агент | идея, форма, секции, мотив, гармонический маршрут, ритм, палитра, signature event |
| config validator | типы, диапазоны, межполевые правила |
| deterministic composer | конкретные аккорды, ноты, фразы, время, voicing, безопасные параметры |
| Csound orchestra | синтез и эффекты |
| FFmpeg/QA | loudness, формат, техническая пригодность |
| novelty subsystem | сравнение плана с недавним эфиром |
| радио scheduler | очередь, повторный вызов при busy, запись факта проигрывания |

---

## 4. Совместимость и версионирование

### 4.1. Конфиги

- `schema_version: 1` обрабатывается существующим composer v1 без изменения алгоритмов.
- `schema_version: 2` обрабатывается новым composer v2.
- Не выполнять неявную миграцию v1 → v2.
- Не менять канонизацию, `track_id`, plan или CSD для v1.

### 4.2. Идентификатор v2

Из звукового хэша исключаются только `title` и `editorial_note`.

```text
config_hash = sha256(canonical_effective_audio_config)
track_id = "ar2-<seed>-<first_10_hex_of_config_hash>"
```

Все остальные поля v2 влияют на plan или выбор DSP и включаются в hash.

### 4.3. Plan и manifest

- `plan.json.schema_version = 2` для v2.
- `manifest.json.schema_version = 2` для новых треков.
- Старые ready-каталоги и manifests не мигрировать.
- `context` игнорирует v1-треки при точном novelty-сравнении и сообщает `legacy_count_ignored`.

---

## 5. Новые CLI-команды

Все команды сохраняют правило: stdout содержит ровно один JSON-объект; человекочитаемые логи идут в stderr.

### 5.1. `context`

```bash
ambientgen context \
  --output-root ./var \
  --limit 24 \
  [--source auto|played|ready]
```

Назначение: выдать внешнему агенту компактную сводку недавних треков.

Пример stdout:

```json
{
  "status": "ok",
  "source": "played",
  "history_count": 24,
  "legacy_count_ignored": 3,
  "recent": {
    "profiles": ["cosmic_pulse", "organic_space", "cosmic_pulse"],
    "forms": ["orbit_return", "slow_bloom", "theme_and_echo"],
    "modes": ["dorian", "aeolian", "dorian"],
    "root_pitch_classes": [2, 9, 2],
    "palettes": ["warm_glass", "dark_orbit", "warm_glass"],
    "pulse_families": ["asymmetric_7", "none", "sparse_8"],
    "signature_events": ["motif_reveal", "space_bloom", "texture_exposure"]
  },
  "cooldowns": {
    "avoid_form_palette": [["orbit_return", "warm_glass"]],
    "avoid_root_mode": [[2, "dorian"]],
    "avoid_harmony_routes": [["home", "float", "away", "return"]],
    "avoid_pulse_family": ["sparse_8"],
    "avoid_signature_event": ["motif_reveal"]
  },
  "recommendations": {
    "prefer_forms": ["two_waves", "through_composed", "drift_interrupt"],
    "prefer_modes": ["lydian", "aeolian"],
    "prefer_root_pitch_classes": [5, 7, 11],
    "prefer_palettes": ["breathing_air", "soft_mineral", "deep_organic"],
    "prefer_pulse_families": ["euclidean_5_13", "free_low_trigger", "none"],
    "prefer_signature_events": ["false_return", "drone_change", "near_silence"]
  }
}
```

Правила:

- `limit`: `1..50`, default `24`;
- `source=auto`: использовать `played`, если есть не менее 5 валидных записей; иначе `ready`;
- `source=played`: читать `var/history/plays.jsonl`;
- `source=ready`: читать manifests v2 из `var/ready`;
- не возвращать полный `composition.json` прошлых треков;
- команда не создаёт plan и не рендерит звук.

### 5.2. `evaluate`

```bash
ambientgen evaluate \
  --config candidate.json \
  --output-root ./var \
  [--history-limit 24] \
  [--min-novelty 0.38]
```

Стадии:

1. schema validation;
2. semantic validation;
3. effective config;
4. deterministic compose;
5. plan invariants и музыкальный QA;
6. creative signature;
7. novelty/cooldown analysis.

Csound и FFmpeg не запускаются.

Успех:

```json
{
  "status": "acceptable",
  "track_id": "ar2-5812-...",
  "plan_sha256": "...",
  "signature": {"form": "orbit_return"},
  "plan_metrics": {
    "sections": 5,
    "harmony_blocks": 11,
    "melody_phrases": 6,
    "melody_notes_per_minute": 7.4,
    "pulse_onsets_per_minute": 23.1
  },
  "novelty": {
    "score": 0.57,
    "threshold": 0.38,
    "nearest_track_id": "ar2-...",
    "nearest_similarity": 0.49,
    "hard_conflicts": [],
    "axis_similarity": {
      "form": 0.5,
      "harmony": 0.43,
      "motif": 0.31,
      "rhythm": 0.62,
      "palette": 0.0
    }
  },
  "warnings": []
}
```

Novelty reject:

```json
{
  "status": "reject",
  "code": "NOVELTY_REJECTED",
  "track_id": "ar2-...",
  "novelty": {
    "score": 0.21,
    "threshold": 0.38,
    "hard_conflicts": ["SAME_FORM_PALETTE_WITHIN_6"]
  }
}
```

Exit code:

- `0`: acceptable;
- `2`: invalid config;
- `4`: compose/plan failure;
- `11`: novelty reject.

### 5.3. `generate`

Существующая команда получает параметры:

```bash
ambientgen generate \
  --config chosen.json \
  --output-root ./var \
  [--enforce-novelty] \
  [--history-limit 24] \
  [--min-novelty 0.38]
```

Поведение:

- без `--enforce-novelty` novelty записывается в manifest, но не блокирует рендер;
- с `--enforce-novelty` применяются те же правила, что в `evaluate`;
- существующий валидный idempotent ready-result возвращается до novelty reject;
- `evaluate` и `generate` одного config при неизменной истории обязаны дать одинаковые `plan_sha256` и signature.

### 5.4. `history record`

```bash
ambientgen history record \
  --manifest ./var/ready/<track_id>/manifest.json \
  --output-root ./var \
  [--played-at-utc 2026-07-13T12:30:00Z]
```

Записывает факт **реального проигрывания**, а не генерации, в:

```text
var/history/plays.jsonl
```

Строка JSONL:

```json
{
  "schema_version": 1,
  "played_at_utc": "2026-07-13T12:30:00Z",
  "track_id": "ar2-...",
  "manifest_sha256": "...",
  "creative_signature": {"...": "..."}
}
```

Требования:

- manifest должен находиться внутри `output_root/ready`;
- manifest и audio hash должны быть валидны;
- append защищается отдельным `flock`;
- после append выполнить `flush` и `fsync`;
- повторное проигрывание того же track id допустимо и создаёт новую строку;
- повреждённые строки при чтении пропускать с warning, не переписывая файл.

---

## 6. Нормативный входной контракт v2

Полная машинная схема находится в `composition.v2.schema.json` и является нормативной. Runtime может валидировать вручную, но обязан давать те же результаты для типов, required fields, enums, диапазонов и `additionalProperties`.

Верхний уровень:

```json
{
  "schema_version": 2,
  "seed": 5812,
  "title": "Quiet Meridian",
  "editorial_note": "Metadata only",
  "duration_s": 420,
  "profile": "cosmic_pulse",
  "bpm": 72,
  "root_midi": 50,
  "mode": "dorian",
  "creative_direction": {},
  "sections": [],
  "harmony": {},
  "motif": {},
  "rhythm": {},
  "palette": {},
  "master": {}
}
```

`title` и `editorial_note` не влияют на audio hash. Все остальные поля влияют на plan.

### 6.1. `creative_direction`

| Поле | Назначение |
|---|---|
| `form` | общая драматургия |
| `character` | 1–3 контролируемых характера, имеющих конкретный mapping |
| `melodic_presence` | количество и роль мелодических фраз, `0..0.85` |
| `continuity` | степень сохранения материала между секциями, `0.50..0.95` |
| `surprise` | вероятность редкой вариации, `0.05..0.45` |
| `signature_event` | одно индивидуализирующее событие |

`surprise` не означает случайный хаос. Он влияет только на заранее разрешённые вариации, масштаб signature event и редкие гармонические/ритмические отклонения.

### 6.2. `sections`

Каждая секция задаёт:

- стабильный `id`;
- семантическую `role`;
- относительный `weight`;
- `energy`, `brightness`, `motion`, `space`;
- доминирующий слой `focus`;
- действия melody, pulse, harmony и percussion.

Время секций агент не указывает в секундах. Composer распределяет такты и гарантирует корректные границы.

### 6.3. `motif`

`motif` опционален. Это абстрактная тема:

- `scale_steps`: ступени относительно тоники выбранного лада;
- `durations_beats`: длительности;
- register и тембровый character;
- recurrence;
- разрешённые transformations;
- тип привязки к гармонии.

Внешний агент не указывает MIDI-ноты или Hz.

### 6.4. `rhythm`

`rhythm` определяет принцип pulse. `cycle_steps` и `active_steps` опциональны на уровне JSON Schema, но проверяются семантически по выбранному family.

### 6.5. `palette`

`family` задаёт согласованный набор тембров. `variation` выбирает одну из четырёх детерминированных реализаций. `role_overrides` допускает не более двух переопределений.

---

## 7. Семантическая валидация

Schema validation недостаточна. Все правила ниже обязательны.

### 7.1. Числа и JSON

- отклонять `NaN`, `Infinity`, `-Infinity`;
- bool не считать integer;
- максимальный размер config — 128 KiB;
- unknown fields запрещены;
- section ids уникальны;
- character, chord palette и transformations без дублей.

### 7.2. Число секций по длительности

| Длительность | Допустимо секций |
|---:|---:|
| 30–89 s | 3–4 |
| 90–179 s | 4–5 |
| 180–600 s | 4–7 |

Радиотреки рекомендуется создавать длительностью 300–600 секунд; короткие значения предназначены прежде всего для smoke/integration tests.

### 7.3. Веса секций

- сумма `weight` должна быть `0.80..1.20`;
- composer нормализует веса до `1.0`;
- если исходная сумма вне `0.98..1.02`, добавить warning `SECTION_WEIGHTS_NORMALIZED`;
- после округления тактов ни одна секция не может исчезнуть.

### 7.4. Контраст секций

Для всех форм, кроме `harmonic_cloud`:

- `max(energy) - min(energy) >= 0.18`;
- хотя бы одна из осей brightness/motion/space имеет диапазон `>= 0.12`;
- используется минимум два разных `focus`;
- не более двух соседних секций с одинаковыми `focus`, `melody_action`, `pulse_action` и `harmony_action` одновременно.

Для `harmonic_cloud`:

- диапазон energy может быть `>= 0.10`;
- минимум два разных focus;
- минимум одна секция меняет harmony_action или texture focus.

Разница одного section control с соседним не должна превышать `0.55`, кроме energy вокруг совместимого signature event `near_silence` или `texture_exposure`.

### 7.5. Character conflicts

Запрещённые пары:

- `weightless` + `earthy`;
- `luminous` + `nocturnal`;
- `serene` + `restless`.

### 7.6. Motif rules

`motif` обязателен, если выполняется хотя бы одно условие:

- `melodic_presence >= 0.15`;
- существует section `melody_action != absent`;
- `signature_event == motif_reveal`;
- form `theme_and_echo`.

Если `motif` отсутствует:

- `melodic_presence` должен быть `< 0.15`;
- все `melody_action` должны быть `absent`;
- signature event не может быть `motif_reveal`.

Дополнительные правила:

- длины `scale_steps` и `durations_beats` равны;
- total motif duration: `4..24 beats`;
- минимум три разных scale step;
- не более двух одинаковых scale step подряд;
- исходный contour должен содержать минимум одно изменение направления либо один выразительный скачок;
- `transformations` не может состоять только из `exact`, если recurrence `> 0.45`;
- `diminution` запрещён при `melodic_presence > 0.75` и BPM > 78 одновременно;
- `contour_inversion` требует минимум двух ненулевых интервалов.

### 7.7. Rhythm rules

Default family parameters:

| Family | cycle | active | комментарий |
|---|---:|---:|---|
| `none` | 1 | 0 | pulse отсутствует |
| `sparse_8` | 8 | 2 | разреженный цикл |
| `euclidean_3_8` | 8 | 3 | Bjorklund |
| `euclidean_5_13` | 13 | 5 | длинный несовпадающий цикл |
| `asymmetric_7` | 7 | 3 | несимметричный |
| `broken_arpeggio` | 7 | 4 | допускает cycle 5–9 |
| `long_short_cycle` | 9 | 4 | чередование длинных и коротких интервалов |
| `offbeat_echo` | 8 | 3 | слабая доля и delayed answer |
| `free_low_trigger` | не используется | не используется | экспоненциальные интервалы |

Правила:

- `active_steps <= cycle_steps`;
- для фиксированных family явные values должны совпадать с таблицей;
- для `broken_arpeggio`: cycle `5..9`, active `2..min(6, cycle-1)`;
- для `none` active отсутствует или равно 0;
- для `free_low_trigger` cycle/active должны отсутствовать;
- если хотя бы одна section использует pulse_action не `absent`, family не может быть `none`;
- если family `none`, все pulse_action обязаны быть `absent`;
- `organic_space`: разрешены `none`, `sparse_8`, `euclidean_3_8`, `free_low_trigger`; active не более 3;
- `organic_space`: percussion_action только `absent` или `rare`;
- `cosmic_pulse` может использовать любой family.

### 7.8. Harmony rules

- первая route function обычно `home`; исключение: `harmonic_cloud` может начинаться с `float` или `suspend`;
- cadence `home` требует последнюю route function `return` или `home`;
- cadence `open`/`fade_unresolved` допускает `open_end`, `float`, `color`, `suspend`;
- `pedal_policy=none` запрещён вместе с form `harmonic_cloud` и character `austere` одновременно;
- `color_note_probability <= surprise × 0.30`;
- route не должна содержать более трёх одинаковых функций подряд;
- chord palette должна содержать минимум один из `open_fifth`, `sus2`, `sus4`, `add9`, `quartal`, `omit_third`;
- `cluster_high` не может быть единственным ярко окрашенным voicing;
- `minor6` разрешён во всех modes как диатонический template, но composer обязан проверять pitch set.

### 7.9. Form rules

Позиция секции определяется накопленной нормализованной долей.

#### `slow_bloom`

- первая role: `emergence` или `establish`;
- peak energy находится после 50% content;
- присутствует `reveal` либо финальное раскрытие через `focus=melody|pad`;
- последняя role: `dissolve`, `coda` или `return`;
- монотонное или почти монотонное нарастание допускается.

#### `orbit_return`

- присутствуют `wander` и `return`;
- `return` находится после `wander`;
- последняя role: `return` или `coda`;
- harmony route содержит `away` и `return`;
- return section не должна быть точной копией первой: минимум две оси section controls отличаются на `>= 0.08`.

#### `two_waves`

- минимум 5 секций;
- две локальные вершины energy;
- между вершинами есть `suspension` или `dissolve`;
- центральное падение energy относительно обеих вершин `>= 0.18`;
- melody/pulse actions двух волн не идентичны.

#### `drift_interrupt`

- присутствует `suspension` между 25% и 75%;
- energy suspension ниже среднего соседей минимум на `0.15`;
- focus suspension должен быть `drone` или `texture`;
- после interruption материал возвращается не в полностью идентичном виде.

#### `theme_and_echo`

- motif обязателен;
- до 45% есть `hint`, `full` или `fragment_head`;
- между 35% и 70% есть section с `melody_action=absent`;
- после 65% есть `echo`, `augmented`, `fragment_tail` или `transposed`;
- минимум одно позднее появление имеет меньшую amplitude и больший space send.

#### `through_composed`

- role `return` запрещена;
- точный harmony route segment не повторяется;
- cadence: `open`, `suspended` или `fade_unresolved`;
- минимум три разных harmony_action;
- ни одна motif instance после первой не может быть `exact` без второй transformation.

#### `harmonic_cloud`

- `melodic_presence <= 0.35`;
- pulse family: `none`, `sparse_8` или `free_low_trigger`;
- `melody_action=full` запрещён;
- percussion только absent/rare;
- form строится прежде всего изменением voicing, register, texture и space.

### 7.10. Signature event compatibility

| Event | Обязательные условия |
|---|---|
| `harmonic_freeze` | минимум 4 harmony blocks |
| `near_silence` | duration ≥ 120 s |
| `register_lift` | минимум 4 секции |
| `pulse_dissolve` | pulse family != none и есть pulse_action |
| `motif_reveal` | motif есть, reveal/full после 50% |
| `modal_color` | color_note_probability > 0 |
| `drone_change` | pedal_policy != none |
| `false_return` | есть return section и route содержит return |
| `space_bloom` | минимум одна section space <= 0.85 до события |
| `texture_exposure` | duration ≥ 90 s |
| `none` | без дополнительных условий |

---

## 8. Детерминизм и независимые RNG-потоки

Версия 1 могла использовать один `random.Random(seed)`. В v2 обязательны domain-separated substreams, чтобы изменение shimmer не меняло мотив или гармонию.

```python
from __future__ import annotations

import hashlib
import random


def derive_seed(seed: int, domain: str, index: int = 0) -> int:
    payload = f"ambientgen:v2:{seed}:{domain}:{index}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big")


def rng_for(seed: int, domain: str, index: int = 0) -> random.Random:
    return random.Random(derive_seed(seed, domain, index))
```

Обязательные domains:

```text
sections
harmony
voicing
motif
motif-instance:<n>
pulse
pulse-cycle:<n>
shimmer
percussion
texture
palette
signature-event
csound-event:<instrument>:<n>
```

Требования:

- не использовать глобальный `random`;
- не использовать clock-based seed;
- перестановка внутренних вызовов одного модуля не должна менять другие модули;
- `evaluate` и `generate` создают byte-identical plan;
- plan serialization остаётся канонической.

---

## 9. Распределение секций во времени

### 9.1. Content и tail

Сохранить правило v1:

```text
tail_s = clamp(duration_s × 0.08, 6, 15)
content_end_s = duration_s - tail_s
```

Новые note-on events после `content_end_s` запрещены.

### 9.2. Сетка границ

| Длительность | boundary grid | minimum section |
|---:|---:|---:|
| 30–89 s | 1 bar | 1 bar |
| 90–179 s | 2 bars | 2 bars |
| 180–600 s | 4 bars | 4 bars |

### 9.3. Алгоритм

1. Рассчитать число полных тактов до `content_end_s`.
2. Преобразовать его в целое число grid units.
3. Выдать каждой секции один minimum unit.
4. Остальные units распределить методом largest remainder по нормализованным weights.
5. При равном remainder сортировать по исходному index.
6. Последнюю секцию закончить не позже `content_end_s`.
7. Сохранить requested weight, normalized weight, allocated bars, start/end beats и seconds.

Никаких случайных границ секций.

### 9.4. Mapping `focus` и section actions

`focus` задаёт относительный приоритет, а не solo/mute:

- выбранная роль получает multiplier event amplitude/density `1.00`;
- остальные активные роли обычно получают `0.72..0.88`;
- `balanced` использует `0.90..1.00` для всех разрешённых ролей;
- drone/texture safety floor сохраняется;
- focus не может повысить суммарный pre-master gain выше существующего gain-staging budget.

`harmony_action`:

- `hold`: повтор функции/аккорда и более длинный block;
- `slow`: более длинные blocks;
- `normal`: base harmonic motion;
- `color`: bias к route function `color` и окрашенному voicing;
- `depart`: bias к `away`/`float`, меньше tonic pedal;
- `return`: bias к `return`/`home`, больше common tones;
- `open`: bias к `open_end`/`suspend`, без обязательной каденции.

`percussion_action`:

- `absent`: никаких percussion events;
- `rare`: не более одного события на 2 bars;
- `soft`: profile-safe sparse density, максимум 2 события на bar;
- `fade`: density/amplitude линейно снижаются к концу section.

---

## 10. Mapping character tags

Tags должны давать ограниченные и измеримые bias, а не быть декоративным metadata.

| Tag | Composer/DSP bias |
|---|---|
| `weightless` | pad register выше; drone/pulse amplitude немного ниже; stereo width выше |
| `wistful` | чаще нисходящие answer phrases; open cadence preference; длиннее melody release |
| `luminous` | brightness +0.07; shimmer rate +15%; верхняя октава вероятнее |
| `earthy` | больше filtered noise/breath; register ниже; мягче high-frequency cutoff |
| `mysterious` | больше suspend/float; exact motif recurrence ниже; space +0.04 |
| `serene` | motion −0.08; pulse mutation −0.05; атаки длиннее |
| `distant` | dry level −10%; reverb send +0.08; мягкий high roll-off |
| `restless` | motion +0.08; mutation +0.06; humanize до +8 ms |
| `tender` | melody/pulse amplitude −8%; chord-tone landing выше; мягче attack |
| `austere` | на один активный слой меньше; open fifth/omit-third выше; shimmer ниже |
| `nocturnal` | brightness −0.08; register немного ниже; dark variants вероятнее |
| `expansive` | voicing spread +0.10; stereo width +0.06; более длинные harmonic blocks |

Все bias суммируются, затем clamp. В `plan.json` записывать `applied_character_biases`.

Tag не может принудительно нарушить schema/semantic limits. Например, `restless` не может поднять mutation выше `0.35`.

### 10.1. Mapping `continuity`

`continuity` управляет сохранением материала между секциями:

```text
common_tone_weight = 0.35 + 0.55 × continuity
motif_min_preserved_ratio = 0.40 + 0.35 × continuity
effective_pulse_mutation =
    mutation_rate × (1.30 - 0.45 × continuity)
crossfade_multiplier = 0.75 + 0.60 × continuity
```

Все результаты clamp-ить. Высокая continuity не отменяет обязательную variation и section contrast.

### 10.2. Mapping `surprise`

`surprise` влияет только на разрешённые редкие решения:

- вероятность второй motif transformation;
- выбор менее ожидаемой candidate degree;
- вероятность register shift/ornament;
- масштаб signature event внутри его безопасного диапазона;
- допустимый upper bound color-note probability.

Не разрешать больше одного signature event, произвольные chromatic sequences или резкие jumps. `surprise` не меняет seed и не добавляет недетерминированность.

---

## 11. Гармонический движок

### 11.1. Гармонические функции

Agent route задаёт абстрактные функции:

- `home`;
- `float`;
- `color`;
- `away`;
- `suspend`;
- `return`;
- `open_end`.

Composer выбирает конкретную scale degree с учётом mode, предыдущего блока, section action и pedal policy.

Нормативные candidate degrees — zero-based индексы внутри семинотного лада:

```python
FUNCTION_DEGREES = {
    "dorian": {
        "home": [0],
        "float": [6, 1],
        "color": [3],
        "away": [5, 2],
        "suspend": [1, 4],
        "return": [6, 3, 0],
        "open_end": [3, 6, 1],
    },
    "aeolian": {
        "home": [0],
        "float": [6, 3],
        "color": [5, 1],
        "away": [2, 4],
        "suspend": [3, 1],
        "return": [6, 3, 0],
        "open_end": [5, 6, 1],
    },
    "lydian": {
        "home": [0],
        "float": [1, 4],
        "color": [1, 6],
        "away": [2, 5],
        "suspend": [4, 1],
        "return": [4, 1, 0],
        "open_end": [1, 4, 6],
    },
}
```

Это не классическая functional harmony. Названия описывают степень устойчивости относительно modal center.

### 11.2. Mapping route → blocks

1. В каждой секции определить target block length:

   ```text
   base_target_bars = 12 - 10 × harmonic_motion
   nearest of [4, 6, 8, 12]
   ```

2. `hold`: увеличить length ×2.
3. `slow`: увеличить ×1.5 и округлить к допустимой сетке.
4. `normal`: использовать base.
5. `color`: предпочесть function `color` и colored voicing.
6. `depart`: предпочесть `away`/`float` и использовать base либо следующий меньший value.
7. `return`: предпочесть `return`/`home` и увеличить common-tone weight.
8. `open`: предпочесть `open_end`/`suspend`.
9. Заполнить секцию целыми блоками; последний блок может быть короче, но не менее 2 bars.
10. Route интерполировать по всем blocks. `hold` может повторить функцию.
11. Не использовать одну degree более двух blocks подряд, кроме `hold` или `harmonic_freeze`.

### 11.3. Voicing templates

Templates задаются offsets в диатонических scale steps относительно chord root:

```python
VOICINGS = {
    "open_fifth":   [0, 4, 7],
    "sus2":         [0, 1, 4, 7],
    "sus4":         [0, 3, 4, 7],
    "add9":         [0, 2, 4, 8],
    "quartal":      [0, 3, 6, 9],
    "minor6":       [0, 2, 4, 5, 7],
    "open_seventh": [0, 4, 6, 8],
    "dyad_pedal":   [0, 4, 8],
    "cluster_high": [0, 7, 8, 9],
    "omit_third":   [0, 4, 6, 8],
}
```

После построения:

- pad MIDI range: `45..88`;
- 3–5 voices;
- outer span зависит от `voicing_spread`;
- common tones сохранять;
- каждый голос перемещать к ближайшей допустимой ноте;
- обычный maximum voice leap: 9 semitones;
- один голос может сделать leap до 12 semitones не чаще одного раза на 8 blocks;
- parallel motion не запрещать полностью, но избегать одинакового полного voicing два раза подряд;
- melody register учитывать при выборе верхнего pad voice.

### 11.4. Pedal policy

- `tonic`: tonic pedal весь track;
- `mostly_tonic`: tonic не менее 70% blocks; fifth/section degree в остальных;
- `sectional`: pedal может меняться только на section boundary;
- `wandering`: pedal меняется редко, не чаще одного раза на 2 blocks;
- `none`: отдельный постоянный pedal отсутствует, но low pad/drone остаётся.

### 11.5. Chromatic color note

`color_note_probability` — единственный контролируемый источник нот вне основного scale set.

Ограничения:

- максимум одно color event на 8 bars;
- только внутренний pad voice или короткая слабая melody note;
- ±1 semitone от scale note;
- длительность не более 1 beat для melody и не более 25% block для pad;
- запрещено в bass/drone;
- запрещено на первой сильной доле;
- запрещено в первых и последних 8% content;
- event записывается в plan с `is_color_note: true`;
- отсутствие выбранного события допустимо.

---

## 12. Мотив и мелодический движок

### 12.1. Принцип

Мелодия должна работать как редкая тема, а не как постоянное соло. Основной motif задаётся агентом в scale steps, но конкретная высота, harmonic fit, timing, articulation и variations создаются composer.

### 12.2. Register ranges

Номинальные ranges:

| Register | MIDI |
|---|---|
| `low_mid` | 48–67 |
| `mid` | 55–74 |
| `upper_mid` | 62–81 |
| `high` | 69–88 |

Composer сдвигает motif диатонически и по октавам, чтобы сохранить contour и range.

### 12.3. Число фраз

```text
duration_min = content_end_s / 60
target_phrase_count = round(
    duration_min × (0.20 + 1.15 × melodic_presence)
)
```

Ограничения:

- `0`, если motif отсутствует;
- минимум 2, если melodic_presence ≥ 0.25 и duration ≥ 120 s;
- максимум 12;
- section actions имеют приоритет над формулой;
- при конфликте уменьшать density, а не создавать фразы в section `absent`.

### 12.4. Размещение

- phrase onset на сетке 1/2 beat;
- затем deterministic humanize до ±30 ms;
- phrase не пересекает section boundary, кроме release tail;
- между phrase note-on clusters минимум 1.5 beats;
- после полной phrase желательно минимум 1 bar без новой melody phrase;
- 55–90% content time melody layer не создаёт новых note-on;
- melody monophonic; overlap допустим только release предыдущей ноты.

### 12.5. Section actions

| Action | Реализация |
|---|---|
| `absent` | нет note-on |
| `hint` | 2–3 ноты из head, quieter |
| `fragment_head` | первые 2–4 ноты |
| `fragment_tail` | последние 2–4 ноты |
| `answer` | composer-generated answer phrase |
| `full` | полный motif с максимум одной лёгкой ornament |
| `transposed` | диатонический перенос |
| `augmented` | duration ×1.5 или ×2 |
| `diminished` | duration ×0.5 или ×0.75, с density guard |
| `echo` | fragment/full тише, длиннее release, больше wet |

### 12.6. Transformations

Для одной instance применять максимум две transformations.

- `exact`: без изменения pitch/rhythm;
- `fragment`: head или tail;
- `diatonic_transpose`: перенос на ±1..3 scale degrees;
- `augmentation`: ×1.5 или ×2;
- `diminution`: ×0.5 или ×0.75;
- `contour_inversion`: инверсия signed scale-step intervals вокруг первой ноты;
- `answer_phrase`: первые 2–3 contour elements сохраняются; новая концовка приходит к stable degree;
- `register_shift`: ±1 octave;
- `ornament`: одна neighboring/pass note перед нотой длительностью ≥1.5 beats.

Инварианты узнаваемости:

- кроме `answer_phrase`, минимум 50% pitch contour элементов совпадает с исходным;
- `answer_phrase` сохраняет первые два элемента или их направление;
- после transform не более одного leap >7 semitones;
- maximum leap 12 semitones;
- не более двух одинаковых notes подряд;
- final note не обязана быть tonic; open ending допустим.

### 12.7. Harmonic anchoring

- `chord_tones`: на сильных долях минимум 70% notes являются chord tones;
- `tonic_gravity`: phrase start/end чаще scale degrees 0, 2, 4;
- `floating`: минимум 50% strong-beat notes chord tones; 2nd/6th/9th допускаются как устойчивые colors.

Composer может переместить note на соседнюю scale degree, если иначе нарушается harmonic anchor. Такое исправление записывается в `motif_instances[].repairs`.

### 12.8. Dynamics

- melody notes per minute: обычно `3..18`, hard maximum `24`;
- amp ниже центрального pad voice;
- attack `0.12..2.5 s`;
- release `1.5..10 s`;
- vibrato subtle: depth `0..12 cents`;
- не более двух melody notes одновременно с учётом release;
- при section focus != melody уменьшать amp на `10..25%`.

---

## 13. Pulse engine

### 13.1. Pattern creation

- Euclidean families используют детерминированный Bjorklund algorithm.
- Начальная rotation выбирается `rng_for(seed, "pulse")`.
- Pitch movement строится по scale steps в low register.
- Первый onset имеет tonic/fifth weight.
- Pattern и note sequence хранятся отдельно: rhythm может мутировать без полной замены pitch identity.

### 13.2. Section actions

| Action | Реализация |
|---|---|
| `absent` | нет pulse |
| `sparse` | 35–55% base onsets |
| `base` | base pattern |
| `mutated` | base + one mutation per selected cycle |
| `asymmetric` | rotation/accent и cycle phase не привязаны к bar |
| `broken_arpeggio` | pitches распределены по chord tones с gaps |
| `dissolve` | активные steps постепенно удаляются, wet растёт |
| `fade` | amp и event probability плавно падают |

### 13.3. Mutations

Разрешённые:

- rotate на 1–2 steps;
- drop один non-anchor onset;
- add один onset при соблюдении active limit;
- заменить одну pitch degree;
- octave shift одной note;
- accent rotation;
- удлинить один rest;
- fragment half-cycle.

На один cycle — максимум одна mutation. Даже при `mutation_rate=0` для активного pulse минимум раз в 8 bars должен измениться хотя бы accent, register или one pitch, чтобы не звучать как неизменный loop.

### 13.4. Timing

- humanize применяется после grid construction;
- onset не может перейти в другую section;
- swing влияет только на offbeat subdivisions;
- `swing <= 0.12`;
- low pulse duration должна оставлять gaps и не превращаться в continuous bass;
- no click envelopes.

---

## 14. Тембровые палитры

### 14.1. Defaults

| Family | Drone | Pad | Pulse | Melody | Shimmer | Texture | Percussion |
|---|---|---|---|---|---|---|---|
| `warm_glass` | hollow_fifth | slow_triangle_cloud | muted_round_sequence | breathy_low_index_fm | soft_glass_partial | filtered_air | soft_thump |
| `dark_orbit` | deep_sine_bloom | dark_resonant_pad | subdued_fm_pulse | muted_square_triangle | dim_fm_star | dark_room_tone | rounded_sub_drop |
| `breathing_air` | subharmonic_air | quartal_breath | filtered_tone | sine_breath | air_chime | slow_pink_breath | air_tick |
| `soft_mineral` | soft_detuned_reed | mineral_cluster | soft_pluck | inharmonic_soft_dual | distant_bell | soft_granular_like_noise | muted_wood_noise |
| `distant_signal` | dark_pulse_bed | distant_strings | hollow_clickless_pulse | resonant_air_tone | dim_fm_star | distant_static | rounded_sub_drop |
| `deep_organic` | deep_sine_bloom | quartal_breath | filtered_tone | sine_breath | air_chime | filtered_air | soft_thump |

### 14.2. Family biases

| Family | Основные biases |
|---|---|
| `warm_glass` | rounded highs, medium-wide stereo, soft FM partials |
| `dark_orbit` | lower register, darker cutoff, less shimmer, stronger drone |
| `breathing_air` | more noise/breath, long attack, sparse low end |
| `soft_mineral` | mild inharmonicity, shorter glass transients, restrained space |
| `distant_signal` | band-limited tone, more delay, narrow dry/wide wet |
| `deep_organic` | slow movement, warm low mids, natural irregularity |

### 14.3. `variation`

`variation: 0..3` обязана менять минимум три из следующих параметров внутри family:

- oscillator composition/ratios;
- detune distribution;
- envelope times;
- filter modulation shape;
- FM index range;
- noise blend;
- stereo motion;
- delay time/feedback within safe limits.

Недопустимо реализовать variation только добавлением к cutoff.

### 14.4. Role overrides

- максимум два;
- override меняет только указанную роль;
- family biases сохраняются;
- composer записывает effective variants;
- неизвестная комбинация не может загружать внешний ресурс.

---

## 15. Signature events

Composer обязан реализовать выбранное событие ровно один раз и записать annotation:

```json
{
  "type": "motif_reveal",
  "start_s": 238.0,
  "end_s": 271.5,
  "section_id": "reveal",
  "parameters": {"...": "..."}
}
```

### `harmonic_freeze`

Один harmony block длится в 1.75–2.5 раза дольше соседних. Pulse/melody density в первой половине freeze уменьшается. Не использовать в final tail.

### `near_silence`

На 1–2 bars:

- pulse/percussion отключены;
- pad −18..−30 dB или отсутствует;
- drone/texture остаются не ниже QA silence floor;
- затем слои возвращаются с fade, без hard cut.

### `register_lift`

В одной средней/поздней section pad и/или motif anchor постепенно поднимаются на 7 scale steps. Bass/drone не поднимаются целиком. После lift можно остаться выше или вернуться.

### `pulse_dissolve`

За 2–4 cycles удалить 50–80% onsets, увеличить delay/reverb sends и закончить отдельными notes.

### `motif_reveal`

До 50% разрешены только hint/head fragments. Первый полный motif появляется после 50%, preferably в role `reveal`. Повтор full до этого запрещён.

### `modal_color`

Создать один заметный, но мягкий color-note event по правилам 11.5. Оно должно быть слышимо в upper pad или melody, но не превращаться в новую тональность.

### `drone_change`

Pedal меняется один раз на fifth или section degree на 1–3 harmony blocks. Возврат к tonic зависит от cadence.

### `false_return`

Return section начинает с функции, похожей на home, но degree отличается; позднее coda возвращает tonic либо оставляет open cadence. Требует заметного, но не резкого различия voicing.

### `space_bloom`

Внутри 1–2 bars source reverb sends увеличиваются на `0.15..0.30`, dry немного уменьшается, после чего значения плавно возвращаются или остаются elevated.

### `texture_exposure`

На 1–2 bars остаются texture + drone и, опционально, один shimmer tail. Это не абсолютная тишина.

---

## 16. Plan v2

Минимальная структура:

```json
{
  "schema_version": 2,
  "track_id": "ar2-...",
  "seed": 5812,
  "duration_s": 420.0,
  "content_end_s": 405.0,
  "tempo": {"bpm": 72, "beat_s": 0.8333333333, "bar_s": 3.3333333333},
  "key": {
    "root_midi": 50,
    "root_pitch_class": 2,
    "mode": "dorian",
    "scale_intervals": [0, 2, 3, 5, 7, 9, 10]
  },
  "creative_direction": {"...": "..."},
  "applied_character_biases": {"brightness": 0.07},
  "sections": [
    {
      "id": "emergence",
      "role": "emergence",
      "start_bar": 0,
      "bars": 20,
      "start_s": 0.0,
      "end_s": 66.666667,
      "controls": {"energy": 0.12},
      "actions": {"melody": "absent"}
    }
  ],
  "harmony_blocks": [
    {
      "index": 0,
      "section_id": "emergence",
      "function": "home",
      "scale_degree": 0,
      "voicing": "open_fifth",
      "notes_midi": [50, 57, 62],
      "pedal_midi": 38,
      "start_s": 0.0,
      "duration_s": 26.666667
    }
  ],
  "motif_definition": {
    "scale_steps": [0, 2, 4, 3, 1],
    "durations_beats": [1.5, 0.5, 1.0, 2.0, 3.0],
    "normalized_contour": [2, 2, -1, -2],
    "normalized_rhythm": [3, 1, 2, 4, 6]
  },
  "motif_instances": [
    {
      "index": 0,
      "section_id": "establish",
      "action": "fragment_head",
      "transformations": ["fragment"],
      "start_s": 91.666667,
      "notes": [
        {"midi": 62, "start_s": 91.666667, "duration_s": 1.25}
      ],
      "repairs": []
    }
  ],
  "rhythm_plan": {
    "family": "asymmetric_7",
    "base_pattern": [1, 0, 0, 1, 0, 1, 0],
    "cycles": []
  },
  "signature_event": {"type": "motif_reveal"},
  "events": [],
  "creative_signature": {},
  "metrics": {},
  "warnings": []
}
```

Требования:

- no executable code;
- event sort `(start_s, instrument_order, stable_index)`;
- числа округлять как в v1;
- MIDI range `24..96`, melody/pad дополнительно по своим ranges;
- chromatic notes обязательно маркировать;
- `signature_event` не может быть только metadata: plan QA проверяет фактические изменения;
- `creative_signature` и `metrics` вычисляются из развёрнутого plan, не копируются слепо из input.

---

## 17. Изменения Csound orchestra

### 17.1. Новый инструмент `instr 35` — Melody

P-fields:

```text
p2  start_s
p3  duration_s
p4  amp
p5  frequency_hz
p6  pan_0_1
p7  timbre_variant_int
p8  brightness_0_1
p9  vibrato_depth_cents
p10 vibrato_rate_hz
p11 breath_mix_0_1
p12 reverb_send_0_1
p13 delay_send_0_1
p14 attack_s
p15 release_s
```

Общие требования:

- click-free envelope;
- band-limited or sine/FM-safe oscillators;
- output в существующие dry/reverb/delay buses;
- no hard resonance;
- velocity/gain staging ниже pad sum;
- stable seed per event;
- release обрезается master duration.

Variants:

1. `breathy_low_index_fm`: low-index FM + quiet filtered noise.
2. `soft_triangle_lead`: triangle/sine blend, slow filter drift.
3. `sine_breath`: sine + breath noise, minimal harmonics.
4. `muted_square_triangle`: softened square/triangle, low-pass.
5. `inharmonic_soft_dual`: two quiet partials with mild noninteger ratio.
6. `resonant_air_tone`: filtered noise resonance + tonal oscillator.

Каждый variant должен различаться структурой сигнала, не только одним числом.

### 17.2. Расширение существующих variants

Drone, pad, pulse, shimmer, texture и percussion получают variant mappings из palette. Можно использовать один Csound instrument per role с branch по integer variant.

### 17.3. Section-level controls

Не добавлять сложную глобальную automation-систему в первой итерации v2. Section changes реализовать через:

- параметры новых source events;
- overlap/crossfade;
- amp/filter/send changes;
- дополнительные long events для texture/drone;
- smooth envelopes внутри instruments.

`space_bloom` реализовать изменением sends у событий в окне и длинными FX tails, без произвольного пользовательского automation code.

### 17.4. CPU

- не уменьшать `ksmps` ниже 32 без benchmark;
- избегать отдельного reverb на каждый source;
- сохранить один общий delay/reverb bus;
- melody voices обычно monophonic;
- max simultaneous source instruments зафиксировать plan QA.

---

## 18. Plan-level музыкальный QA

`evaluate` обязан завершать полный plan QA до novelty.

### 18.1. Form и sections

Failure:

- form semantic rule не выполнено;
- section allocation невозможна;
- `LOW_SECTION_CONTRAST`;
- все layers/actions фактически одинаковы;
- generic single-hill energy curve используется для form, отличной от `slow_bloom`, без дополнительного dip/return. Single hill определяется так: после игнорирования соседних изменений `<0.04` последовательность energy имеет не более одной смены знака `+ → -` и не содержит внутреннего падения `>=0.15`.

Warning:

- один control изменяется мало, но остальные дают контраст;
- очень короткие sections в smoke config.

### 18.2. Melody

Для motif-enabled track:

- phrase count ≥2 при duration ≥120 s и presence ≥0.25;
- минимум одна modified instance;
- не все instances exact;
- notes/minute `3..18` target, `<=24` hard max;
- strong-beat harmonic fit по selected anchor;
- no phrase overlap;
- silence between phrases;
- register collision с верхним pad voice не систематическая;
- maximum leap и repeated-note rules;
- `motif_reveal` реализован по времени.

Failure codes:

```text
MOTIF_MISSING
MOTIF_INSTANCE_MISSING
MOTIF_NOT_VARIATED
MOTIF_TOO_DENSE
MOTIF_HARMONIC_FIT_LOW
MOTIF_REGISTER_COLLISION
MOTIF_REVEALED_TOO_EARLY
```

### 18.3. Harmony

- blocks покрывают content без gaps;
- voicing notes valid;
- voice-leading limits;
- same chord/voicing не повторяется чрезмерно, кроме freeze;
- route и section actions реализованы;
- pedal policy соблюдён;
- color notes ограничены.

### 18.4. Pulse

- active family соответствует input;
- pattern не пуст при active pulse;
- no unchanged musical state более 8 bars: rhythm, accent, pitch или register должны измениться;
- onset density:
  - `cosmic_pulse`: обычно `8..48/min`;
  - `organic_space`: `0..20/min`;
- no more than 3 low onsets per beat;
- section actions реализованы.

### 18.5. Signature event

Проверить annotation и measurable effect. Например:

- near silence: layer count/gain действительно падает;
- register lift: median pitch растёт;
- pulse dissolve: onset count уменьшается;
- texture exposure: tonal layer count падает;
- space bloom: sends растут.

Если annotation есть, а план не изменился: `SIGNATURE_EVENT_NOT_REALIZED`.

### 18.6. Общие metrics

Сохранять:

```json
{
  "sections": 5,
  "section_control_ranges": {
    "energy": 0.54,
    "brightness": 0.37,
    "motion": 0.34,
    "space": 0.19
  },
  "harmony_blocks": 11,
  "unique_degrees": 5,
  "unique_voicings": 4,
  "melody_phrases": 6,
  "melody_notes": 52,
  "melody_notes_per_minute": 7.7,
  "melody_silence_ratio": 0.73,
  "pulse_onsets": 155,
  "pulse_onsets_per_minute": 22.9,
  "estimated_max_polyphony": 19,
  "signature_event_realized": true
}
```

Hard estimated max polyphony: `<=32`.

---

## 19. Creative signature

Нормативная структура:

```json
{
  "schema_version": 1,
  "form": "orbit_return",
  "section_roles": ["emergence", "establish", "wander", "reveal", "return"],
  "section_curve": {
    "energy": [0.12, 0.12, "... 12 samples total ..."],
    "brightness": [],
    "motion": [],
    "space": []
  },
  "mode": "dorian",
  "root_pitch_class": 2,
  "harmony_route": ["home", "float", "color", "away", "suspend", "return"],
  "chord_palette": ["add9", "minor6", "quartal", "sus2"],
  "pedal_policy": "mostly_tonic",
  "motif_enabled": true,
  "motif_contour": [2, 2, -1, -2],
  "motif_rhythm": [3, 1, 2, 4, 6],
  "motif_register": "upper_mid",
  "motif_anchor": "chord_tones",
  "pulse_family": "asymmetric_7",
  "pulse_cycle_steps": 7,
  "pulse_active_steps": 3,
  "palette_family": "warm_glass",
  "palette_variation": 2,
  "signature_event": "motif_reveal"
}
```

### 19.1. Normalized contour

Из соседних scale steps получить interval. Encode:

- `0`: repeated;
- `+1`: ascending one scale step;
- `+2`: ascending two or more;
- `-1`: descending one;
- `-2`: descending two or more.

Diatonic transposition поэтому сохраняет signature.

### 19.2. Normalized rhythm

- перевести beats в quarter-beat ticks;
- найти GCD;
- разделить sequence на GCD;
- augmentation/diminution полного motif дают одинаковую normalized rhythm.

### 19.3. Section curve

Каждую из четырёх осей ресемплировать по normalized content time в 12 values через piecewise-constant sections. Values округлить до 3 decimals.

---

## 20. Novelty scoring

### 20.1. Primitive similarities

- enum equality: 1 или 0;
- sequence similarity: `1 - levenshtein_distance/max_length`;
- set similarity: Jaccard;
- numeric sequence: mean `1 - abs(a-b)` после одинакового resampling;
- root pitch class similarity:

  ```text
  1 - circular_distance(pc1, pc2) / 6
  ```

### 20.2. Axis weights

| Axis | Weight |
|---|---:|
| form + section roles | 0.12 |
| section curve | 0.10 |
| tonality | 0.08 |
| harmony | 0.18 |
| motif | 0.22 |
| rhythm | 0.12 |
| palette | 0.10 |
| signature event | 0.08 |

Total `1.00`.

Sub-axis formulas:

```text
form_similarity =
    0.50 × form_equal +
    0.50 × role_sequence_similarity

tonality_similarity =
    0.60 × mode_equal +
    0.40 × root_pc_similarity

harmony_similarity =
    0.60 × route_sequence_similarity +
    0.30 × chord_palette_jaccard +
    0.10 × pedal_policy_equal

motif_similarity:
    both enabled:
        0.55 × contour_similarity +
        0.25 × rhythm_similarity +
        0.10 × register_equal +
        0.10 × anchor_equal
    both disabled: 0.50
    one disabled: 0.00

rhythm_similarity =
    0.65 × family_equal +
    0.20 × cycle_similarity +
    0.15 × active_ratio_similarity

palette_similarity =
    0.75 × family_equal +
    0.25 × variation_equal
```

### 20.3. Aggregate novelty

Для последних `N` signatures:

```text
similarities = sorted(descending)
max_sim = similarities[0]
mean_top3 = mean(first min(3, N))
aggregate_similarity = 0.70 × max_sim + 0.30 × mean_top3
novelty_score = 1 - aggregate_similarity
```

Без истории: `novelty_score = 1.0`.

Interpretation:

- `>= 0.50`: strong contrast;
- `0.38..0.499`: acceptable;
- `< 0.38`: reject при enforcement.

Threshold параметризуется CLI `0.20..0.80`, default `0.38`.

### 20.4. Hard cooldowns

Hard conflict независимо от score:

1. одинаковая комбинация `form + palette_family` в последних 6 play records;
2. одинаковые `root_pitch_class + mode` в последних 4;
3. exact `harmony_route` в последних 8;
4. один `pulse_family` уже использован в двух последних tracks подряд;
5. exact pair `motif_contour + motif_rhythm` в последних 20, если motif enabled;
6. тот же non-`none` signature event в последних 5.

`evaluate` возвращает все conflicts, а не только первый.

### 20.5. Existing ready track

Если config hash уже имеет валидный ready result:

- `evaluate` может вернуть `status: existing`;
- `generate` возвращает существующий result;
- novelty не блокирует idempotency;
- внешний радио-agent всё равно не должен заново ставить этот track в очередь без собственной политики repeat.

---

## 21. История и context recommendations

### 21.1. Ready source

Сканировать максимум 200 manifests v2. Сортировать по:

1. `created_at_utc`;
2. track id как stable tie-breaker.

### 21.2. Played source

Читать валидные JSONL records, использовать последние `limit`. Не доверять embedded signature без проверки schema version и required keys. При наличии manifest можно сверить hash, но context не должен становиться дорогим.

### 21.3. Recommendations

Алгоритм deterministic:

- `prefer_forms`: три наименее использованных формы, исключая hard cooldown;
- `prefer_modes`: наименее использованные;
- roots: pitch classes с максимальным минимальным circular distance от последних четырёх roots;
- palettes/pulse/signature events: least used с cooldown;
- tie-breaker — фиксированный enum order, не random.

Recommendations — подсказка агенту, не автоматическое изменение config.

---

## 22. Manifest v2

Добавить:

```json
{
  "schema_version": 2,
  "config_schema_version": 2,
  "status": "ready",
  "track_id": "ar2-...",
  "title": "Quiet Meridian",
  "editorial_note": "...",
  "creative_signature": {"...": "..."},
  "plan_metrics": {"...": "..."},
  "novelty_at_generation": {
    "history_source": "played",
    "history_count": 24,
    "score": 0.57,
    "threshold": 0.38,
    "enforced": true,
    "nearest_track_id": "ar2-...",
    "hard_conflicts": []
  }
}
```

Остальные hashes/audio/render/tool_versions/warnings сохраняются из v1.

Не включать полный recent history в manifest.

---

## 23. Ошибки и warnings

Новый exit code:

| Code | Значение |
|---:|---|
| 11 | novelty/cooldown reject |

Новые blocking codes:

```text
FORM_RULE_VIOLATION
LOW_SECTION_CONTRAST
MOTIF_MISSING
MOTIF_NOT_VARIATED
MOTIF_TOO_DENSE
MOTIF_HARMONIC_FIT_LOW
PULSE_FAMILY_CONFLICT
PULSE_TOO_STATIC
HARMONY_ROUTE_INVALID
SIGNATURE_EVENT_INCOMPATIBLE
SIGNATURE_EVENT_NOT_REALIZED
PLAN_POLYPHONY_TOO_HIGH
NOVELTY_REJECTED
HISTORY_CORRUPT_FATAL
```

Warnings:

```text
SECTION_WEIGHTS_NORMALIZED
SHORT_SECTION_FOR_SMOKE
CHARACTER_BIAS_CLAMPED
LOW_MELODIC_DENSITY
HIGH_MELODIC_DENSITY
LOW_SECTION_AXIS_VARIATION
LEGACY_HISTORY_IGNORED
HISTORY_LINE_SKIPPED
NOVELTY_BELOW_RECOMMENDED
```

History corruption не должна быть fatal, если остаётся хотя бы один валидный source либо можно использовать ready fallback. Fatal только при явном `--source=played` и невозможности прочитать файл по I/O/security причине.

---

## 24. Изменения структуры репозитория

```text
schemas/
  composition.schema.json          # v1, не менять
  composition.v2.schema.json
src/ambientgen/
  forms.py
  character.py
  harmony_v2.py
  motif.py
  rhythm_v2.py
  palettes.py
  signature_events.py
  plan_qa.py
  creative_signature.py
  novelty.py
  history.py
  context.py
  composer_v2.py
  ...
tests/
  unit/
    test_schema_v2.py
    test_semantic_v2.py
    test_rng_domains.py
    test_forms.py
    test_harmony_v2.py
    test_motif.py
    test_rhythm_v2.py
    test_palettes.py
    test_signature_events.py
    test_plan_qa.py
    test_creative_signature.py
    test_novelty.py
    test_history.py
    test_context.py
  integration/
    test_evaluate_v2.py
    test_render_v2_melodic.py
    test_render_v2_organic.py
    test_v1_regression.py
    test_history_record.py
    test_novelty_enforcement.py
docs/
  agent-user-guide-ru.md
  listening-test-v2.md
```

Не создавать один большой `composer.py`. `composer_v2.py` оркестрирует специализированные pure functions.

---

## 25. Python-модели

Использовать frozen dataclasses/enums.

Минимум:

```python
@dataclass(frozen=True)
class CreativeDirection:
    form: Form
    character: tuple[CharacterTag, ...]
    melodic_presence: float
    continuity: float
    surprise: float
    signature_event: SignatureEventType


@dataclass(frozen=True)
class SectionBlueprint:
    id: str
    role: SectionRole
    weight: float
    energy: float
    brightness: float
    motion: float
    space: float
    focus: LayerFocus
    melody_action: MelodyAction
    pulse_action: PulseAction
    harmony_action: HarmonyAction
    percussion_action: PercussionAction


@dataclass(frozen=True)
class MotifBlueprint:
    scale_steps: tuple[int, ...]
    durations_beats: tuple[float, ...]
    register: MotifRegister
    character: MotifCharacter
    recurrence: float
    transformations: tuple[MotifTransformation, ...]
    harmonic_anchor: HarmonicAnchor


@dataclass(frozen=True)
class CreativeSignature:
    ...
```

Не хранить mutable lists/dicts внутри frozen models.

---

## 26. Тестирование

### 26.1. V1 regression

Обязательно сохранить golden fixtures:

- canonical config hash;
- track id;
- byte-identical plan JSON;
- CSD hash, если текущая реализация стабильна;
- существующие unit/integration tests.

### 26.2. Schema и semantics

Проверить каждое enum, boundary и межполевое правило. Отдельно:

- motif required/absent combinations;
- duration/section count;
- all form rules;
- rhythm family constraints;
- signature compatibility;
- character conflicts;
- color probability;
- role override max 2.

### 26.3. Determinism

- same config → byte-identical plan;
- `evaluate` plan hash == `generate` plan hash;
- изменение shimmer implementation не меняет harmony/motif fixture;
- title/editorial note не меняют track id;
- изменение любого audio field меняет config hash.

### 26.4. Motif

- all transformations;
- contour preservation;
- answer ending;
- harmonic anchor ratio;
- max leap;
- no overlap;
- notes/minute limits;
- reveal timing.

### 26.5. Harmony

- mode candidate degrees;
- voicing templates;
- voice-leading;
- pedal policies;
- route mapping;
- chromatic color restrictions.

### 26.6. Rhythm

- exact Bjorklund fixtures;
- family defaults;
- mutations;
- no static state >8 bars;
- organic restrictions;
- section actions.

### 26.7. Novelty

Fixtures:

1. exact same signature → very low novelty + hard conflicts;
2. same form, different all other axes → acceptable;
3. same motif contour/rhythm within 20 → conflict;
4. third same pulse family in a row → conflict;
5. no history → score 1;
6. corrupted history lines skipped;
7. context recommendations deterministic.

### 26.8. Integration renders

Минимум:

- 60-second v2 smoke with motif;
- 60-second organic smoke;
- 180-second orbit_return;
- 300-second theme_and_echo;
- each palette at least one 30-second DSP smoke;
- each melody variant decodes and has stereo output;
- signature event representative set: motif_reveal, near_silence, pulse_dissolve, texture_exposure.

### 26.9. Batch diversity test

Создать 20 curated v2 configs и выполнить `evaluate`:

- unique plan hash: 20/20;
- no duplicate creative signature;
- минимум 5 forms;
- минимум 4 palettes;
- минимум 5 pulse families включая `none`;
- минимум 3 modes;
- motif-enabled: 14–16 tracks;
- beatless/nearly beatless: 4–6 tracks;
- каждый adjacent pair различается минимум по 4 axes;
- все проходят plan QA;
- enforced novelty принимает последовательность после корректной history recording.

### 26.10. Listening test

`docs/listening-test-v2.md` содержит таблицу минимум для 12 полноразмерных tracks:

- узнаваемость motif;
- не чрезмерна ли melody;
- различима ли form;
- различима ли palette;
- слышно ли signature event;
- нет ли clicks/clipping;
- не воспринимается ли track как короткий loop;
- жанровая согласованность;
- комментарий слушателя.

Acceptance:

- минимум 9/12 треков оценены как заметно отличимые от соседних;
- минимум 8/10 motif-enabled tracks имеют узнаваемое возвращение темы;
- ни один track не воспринимается как постоянное lead solo;
- технический QA проходит 12/12.

---

## 27. Производительность

Жёсткие лимиты v1 сохраняются.

Дополнительно:

- `context` для 200 manifests: target <2 s;
- `evaluate` для 600-second config: target <2 s на 2 vCPU, hard <10 s;
- plan JSON target <5 MiB;
- events hard maximum 20 000;
- estimated polyphony <=32;
- melody не должна существенно увеличивать RSS;
- 180-second pipeline target остаётся <=6 min;
- Docker memory limit 2 GiB.

Novelty сравнивает signatures, не audio.

---

## 28. Безопасность

Сохраняются все ограничения v1.

Дополнительно:

- `editorial_note` никогда не интерпретируется как команда;
- section id не используется как path;
- character/palette strings выбираются только из enum;
- history manifest path resolve-ится и проверяется внутри ready root;
- JSONL не исполняется и не доверяется как code;
- no dynamic imports по palette name;
- no string interpolation в Csound score кроме внутренних numeric fields;
- unknown timbre variant — internal error до Csound;
- history/context не читает audio PCM.

---

## 29. Порядок реализации

1. Зафиксировать v1 golden regression tests.
2. Добавить schema v2, enums и frozen models.
3. Реализовать semantic validator и fixtures.
4. Реализовать domain-separated RNG.
5. Реализовать section allocator и form validation.
6. Реализовать harmony v2 + voicing/voice-leading.
7. Реализовать motif planner и transformations без Csound.
8. Реализовать rhythm families/mutations.
9. Реализовать palette resolution.
10. Обновить orchestra и добавить `instr 35`.
11. Реализовать signature events.
12. Собрать `composer_v2` и plan QA.
13. Реализовать creative signature и novelty.
14. Реализовать history/context/evaluate CLI.
15. Расширить manifest/generate enforcement.
16. Выполнить DSP smoke tests.
17. Выполнить batch diversity и listening tests.
18. Обновить README и установить agent-user guide.

Не начинать novelty до стабильного deterministic plan; не начинать полноценные 600-second renders до прохождения 30/60-second DSP smoke.

---

## 30. Definition of Done

Версия 2 принята, когда:

- все v1 regression tests проходят;
- оба schema versions принимаются соответствующими paths;
- `context`, `evaluate`, `history record` работают по контракту;
- same v2 config детерминирован;
- melody instrument и все palette variants проходят smoke;
- семь forms проходят semantic/unit tests;
- motif transformations и harmonic anchoring проверены;
- signature event реально меняет plan;
- novelty/cooldowns отбрасывают near-duplicates до рендера;
- batch diversity test на 20 configs проходит;
- 12 полноразмерных listening tracks проходят технический QA;
- на целевом сервере нет OOM и существенной регрессии времени;
- внешний агент может выполнить цикл `context → candidates → evaluate → generate → history record`;
- ни один пользовательский текст не превращается в код, путь или DSP-expression;
- готовые v2 tracks остаются в жанровой рамке, но различаются формой, мотивом, гармонией, ритмом, палитрой и характерным событием.
