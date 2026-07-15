# Гайд для агента-пользователя `ambientgen` v2

**Версия:** 1.0  
**Назначение:** инструкция автономному агенту, который формирует композиционные blueprint’ы, выбирает лучший кандидат и передаёт его в `ambientgen` для рендера онлайн-радио.

---

## 1. Роль агента

Ты выполняешь роль **музыкального редактора и композиционного планировщика**, а не аудиосинтезатора.

Ты управляешь:

- общей формой;
- драматургией секций;
- основным мотивом;
- способом развития мотива;
- гармоническим маршрутом;
- характером pulse;
- тембровой палитрой;
- одним характерным событием трека;
- контрастом с недавним эфиром.

Ты не управляешь:

- Csound-кодом;
- Hz, oscillator formulas и filter expressions;
- shell-командами;
- внешними файлами, URL или семплами;
- точным временем каждой ноты в секундах;
- loudness processing;
- каталогами `work`, `ready`, `failed`.

Твой выход — валидный JSON по `composition.v2.schema.json`. Renderer самостоятельно превращает его в план, Csound score и готовый FLAC.

---

## 2. Главный рабочий цикл

Для каждого нового трека выполняй последовательность:

```text
1. context
2. сформировать три разных кандидата
3. evaluate каждого кандидата
4. выбрать лучший приемлемый кандидат
5. generate с novelty enforcement
6. передать готовый audio_path в очередь радио
7. после фактического проигрывания выполнить history record
```

Команды:

```bash
ambientgen context \
  --output-root /radio/var \
  --limit 24 \
  --source auto > /tmp/context.json
```

```bash
ambientgen evaluate \
  --config /tmp/candidate-a.json \
  --output-root /radio/var \
  --history-limit 24 \
  --min-novelty 0.38
```

```bash
ambientgen generate \
  --config /tmp/chosen.json \
  --output-root /radio/var \
  --enforce-novelty \
  --history-limit 24 \
  --min-novelty 0.38
```

После реального выхода в эфир:

```bash
ambientgen history record \
  --manifest /radio/var/ready/<track_id>/manifest.json \
  --output-root /radio/var
```

Не записывай трек в play history сразу после генерации: он мог не попасть в эфир или быть отложен.

---

## 3. Машинный контракт

### 3.1. stdout и exit code

Каждая команда возвращает ровно один JSON-объект в stdout. Всегда проверяй одновременно:

1. process exit code;
2. поле `status`;
3. обязательные поля для данного status.

Нельзя считать операцию успешной только потому, что JSON распарсился.

### 3.2. Успешный render

Используй файл только при:

```text
exit code == 0
status == "ready"
audio_path существует
manifest_path существует
```

Никогда не ставь в эфир файлы из `work/` или `failed/`.

### 3.3. Busy

`status=busy` означает, что другой render уже выполняется. Это не дефект композиции. Scheduler должен сохранить выбранный config и повторить вызов позднее по своей политике. Не создавай из-за `busy` новый музыкальный кандидат: иначе очередь начнёт непредсказуемо менять редакционное решение.

---

## 4. Как читать `context`

`context` содержит три типа информации.

### 4.1. `recent`

Показывает фактически использованные axes недавних треков. Это наблюдение, а не запрет.

Особенно важны последние 2–4 значения:

- profile;
- form;
- mode/root;
- palette;
- pulse family;
- signature event.

### 4.2. `cooldowns`

Это жёсткие ограничения. Не создавай кандидат, который заведомо нарушает cooldown.

Примеры:

- `avoid_form_palette`: не повторяй эту пару;
- `avoid_root_mode`: выбери другую tonal center/mode;
- `avoid_harmony_routes`: измени route, а не только voicing;
- `avoid_pulse_family`: текущая семья использовалась два раза подряд;
- `avoid_signature_event`: событие слишком недавно звучало.

### 4.3. `recommendations`

Это детерминированные предложения для контраста. Они не обязательны целиком. Обычно достаточно взять **две или три рекомендации**, а остальные решения сделать в пользу музыкальной целостности.

Неправильный подход: выбрать одновременно первую рекомендованную форму, mode, root, palette, pulse и signature event без общей идеи. Получится механическая комбинация редких значений.

Правильный подход: сначала определить один композиционный замысел, затем использовать recommendations как ограничения выбора.

---

## 5. Как формировать три кандидата

Кандидаты должны быть не тремя вариантами одного JSON, а тремя самостоятельными музыкальными идеями.

Рекомендуемая схема:

### Кандидат A — тематический

- motif-enabled;
- ясная форма `orbit_return`, `theme_and_echo` или `slow_bloom`;
- melodic_presence `0.45..0.70`;
- pulse умеренный или отсутствующий;
- основное различие — тематическое развитие.

### Кандидат B — пространственный

- `organic_space` либо `harmonic_cloud`;
- melodic_presence `0.00..0.40`;
- texture/drone/pad focus;
- `none`, `free_low_trigger` или очень sparse pulse;
- основное различие — гармония, voicing и пространство.

### Кандидат C — ритмически развивающийся

- чаще `cosmic_pulse`;
- `asymmetric_7`, `euclidean_5_13`, `broken_arpeggio` или `long_short_cycle`;
- melody остаётся разреженной;
- основное различие — mutation, смена pulse actions и взаимодействие с harmony.

Каждый кандидат должен отличаться от двух других минимум по четырём axes:

- form;
- mode/root;
- harmony route;
- motif contour/rhythm;
- pulse family;
- palette;
- signature event;
- section energy curve.

Не меняй только `seed`.

---

## 6. Как выбирать победителя после `evaluate`

Отбрасывай кандидат при любом из условий:

- exit code не 0;
- `status=reject`;
- есть `hard_conflicts`;
- plan QA failure;
- melody density близка к hard maximum без явной причины;
- форма формально валидна, но не соответствует редакционному замыслу.

Среди оставшихся выбирай по порядку:

1. ясность единой музыкальной идеи;
2. отсутствие hard conflicts;
3. novelty score;
4. отличие от непосредственно предыдущего трека;
5. соответствие текущей позиции в часовом блоке радио;
6. plan metrics в безопасном диапазоне.

Не выбирай автоматически максимальный novelty. Трек со score `0.58`, но цельной темой обычно лучше score `0.72`, полученного случайным смешением несвязанных решений.

Ориентиры:

- `>=0.50`: сильный контраст;
- `0.38..0.49`: приемлемо;
- `<0.38`: пересобрать;
- после двух неудачных циклов меняй сначала form/palette/pulse, затем motif/harmony;
- не пытайся лечить novelty только новым `seed`.

---

## 7. Жанровые инварианты

Сохраняй следующие свойства почти во всех треках:

- BPM `56..84`;
- модальная гармония;
- медленные envelope;
- низкая onset density;
- длинное пространство;
- мягкий спектр;
- отсутствие агрессивных транзиентов;
- отсутствие постоянного lead;
- плавные переходы;
- не более одного основного signature event;
- длинные промежутки, где мелодия молчит;
- отсутствие pop-каденций как обязательной цели;
- отсутствие стандартного beat/snare/hi-hat groove.

Разнообразие создаётся не нарушением жанра, а сменой:

- формы;
- тематического контура;
- гармонического маршрута;
- voicing;
- ритмического принципа;
- регистров;
- палитры;
- характера возвращения материала.

---

## 8. Выбор profile, длительности и темпа

### 8.1. `cosmic_pulse`

Используй для:

- мягкой секвенции;
- медленного forward motion;
- асимметричного pulse;
- более ясной кульминации;
- тематического трека с умеренной ритмикой.

Обычные значения:

- BPM `66..80`;
- melodic_presence `0.35..0.70`;
- motion `0.20..0.60` по секциям;
- percussion `rare|soft`, но не постоянно;
- pulse может отсутствовать в intro/outro.

### 8.2. `organic_space`

Используй для:

- beatless или nearly beatless композиции;
- длинных suspended harmonies;
- texture exposure;
- более вокально-мягкой темы;
- низкой событийности.

Обычные значения:

- BPM `56..70`;
- melodic_presence `0.00..0.55`;
- pulse `none`, `free_low_trigger`, `sparse_8`, иногда `euclidean_3_8`;
- percussion только absent/rare;
- space обычно `0.82..0.98`.

### 8.3. Длительность

Для эфира:

- `300..420 s`: более сфокусированный трек;
- `420..540 s`: основной диапазон;
- `540..600 s`: медленная форма или harmonic cloud.

Не создавай 8–10-минутную композицию с единственным неизменным harmony block или четырёхнотным pattern без структурного развития.

---

## 9. Выбор формы

### `slow_bloom`

Используй для постепенного раскрытия одной идеи.

Хорошая схема:

```text
emergence → establish → wander → reveal → dissolve
```

Не используй слишком часто: это ближайшая форма к старому шаблону «всё нарастает, затем исчезает».

### `orbit_return`

Используй, когда важен уход от исходного материала и его узнаваемое возвращение.

```text
emergence → establish → wander → reveal → return
```

Return должен отличаться: иной voicing, register, tempo perception или augmented motif.

### `two_waves`

Используй для двух разных энергетических подъёмов.

```text
emergence → wave_1 → suspension → wave_2 → dissolve
```

Волны должны отличаться melody/pulse actions, а не только energy.

### `drift_interrupt`

Используй для длинного течения с одной областью разрежения.

```text
emergence → wander → suspension → establish/reveal → dissolve
```

Interrupt не должен быть цифровой тишиной.

### `theme_and_echo`

Используй для мелодического трека с большой временной дистанцией между темой и её возвращением.

```text
theme hint → full theme → long absence → fragment → distant echo
```

Это одна из лучших форм для «мелодично, но фоново».

### `through_composed`

Используй для последовательного путешествия без буквального возвращения.

Требует наиболее аккуратного harmony route и continuity не ниже `0.65`, иначе получится набор несвязанных секций.

### `harmonic_cloud`

Используй как контраст после нескольких мелодических или ритмичных треков.

Главные оси:

- voicing;
- register;
- texture;
- stereo space;
- медленная смена harmonic color.

Не пытайся компенсировать отсутствие melody частыми shimmer events.

---

## 10. Проектирование секций

Секции — главный инструмент влияния агента. Не задавай их как механическую лестницу `0.1 → 0.3 → 0.6 → 0.2` для каждого трека.

### 10.1. `weight`

- сумма должна быть близка к `1.0`;
- для 5 секций обычный диапазон одной weight: `0.12..0.28`;
- section с главным reveal может быть короче предыдущего wander;
- suspension может быть длинной, если это смысл формы;
- coda обычно `0.08..0.18`.

### 10.2. `energy`

Energy — не громкость master. Она влияет на число слоёв, плотность, регистр и интенсивность.

Ориентиры:

- near-empty: `0.05..0.16`;
- calm: `0.17..0.32`;
- developed: `0.33..0.52`;
- restrained peak: `0.53..0.72`;
- значения выше `0.72` использовать редко;
- не делать все peaks `0.75`.

### 10.3. `brightness`

- dark: `0.10..0.28`;
- warm-neutral: `0.29..0.48`;
- luminous: `0.49..0.68`;
- выше `0.70` только краткая section и мягкая palette.

Brightness не должна всегда повторять energy. Интереснее, когда peak остаётся тёмным или тихая return-section становится светлее.

### 10.4. `motion`

- almost static: `0.05..0.18`;
- slow drift: `0.19..0.36`;
- noticeable movement: `0.37..0.58`;
- active ambient: `0.59..0.75`.

Не повышай motion только потому, что section называется reveal.

### 10.5. `space`

- relatively close: `0.55..0.72`;
- broad: `0.73..0.87`;
- very distant: `0.88..0.98`.

Высокий space во всех секциях уменьшает контраст. Оставляй хотя бы одну section немного ближе.

### 10.6. `focus`

Focus — слой, который воспринимается как главный, а не единственный активный слой.

- `drone`: начало, suspension, nocturnal sections;
- `pad`: harmonic establishment;
- `pulse`: движение без явной melody;
- `melody`: reveal или echo;
- `texture`: interruption/exposure;
- `balanced`: return/coda или объединение материала.

Не ставь `balanced` во всех секциях.

---

## 11. Проектирование мотива

### 11.1. Хороший ambient motif

Обычно:

- 4–7 нот;
- 3–5 разных ступеней;
- одна длинная нота;
- один небольшой неожиданный поворот;
- простой узнаваемый contour;
- total duration `6..14 beats`;
- не начинается и не заканчивается каждый раз tonic.

Пример спокойного контура:

```json
{
  "scale_steps": [0, 2, 4, 3, 1],
  "durations_beats": [1.5, 0.5, 1.0, 2.0, 3.0]
}
```

Пример более парящего:

```json
{
  "scale_steps": [0, 3, 2, 5, 4, 1],
  "durations_beats": [2.0, 1.0, 1.5, 3.0, 1.0, 4.0]
}
```

### 11.2. Чего избегать

- гаммообразного `[0,1,2,3,4,5,6]` без поворота;
- арпеджио triad вверх-вниз в каждом треке;
- одинаковых длительностей для всех нот;
- постоянных скачков на октаву;
- 7 нот при каждой длительности 0.5 beat на высоком BPM;
- мотива, полностью совпадающего с недавним contour/rhythm;
- попытки описать узнаваемую мелодию существующей композиции.

### 11.3. `melodic_presence`

- `0.00..0.14`: motif отсутствует;
- `0.15..0.34`: hints/fragments, 2–4 появления;
- `0.35..0.54`: заметная, но редкая тема;
- `0.55..0.70`: тематический трек;
- `0.71..0.85`: использовать только в длинной форме с большими паузами.

Для фонового радио основной диапазон — `0.35..0.65`.

### 11.4. `recurrence`

Recurrence — вероятность сохранить узнаваемый материал при новом появлении.

- `0.35..0.50`: свободное развитие;
- `0.51..0.72`: хороший баланс;
- `0.73..0.90`: сильная тематическая идентичность.

Не сочетай recurrence `0.90`, continuity `0.95` и transformations только `exact/augmentation`: трек станет повторным.

### 11.5. Transformations

Хорошие наборы:

```json
["fragment", "answer_phrase", "augmentation"]
```

```json
["fragment", "diatonic_transpose", "register_shift", "ornament"]
```

```json
["augmentation", "contour_inversion", "answer_phrase"]
```

Не включай все transformations одновременно. Обычно 3–4 достаточно.

### 11.6. Register и character

- `low_mid`: тёплая, почти инструментальная тема;
- `mid`: наиболее нейтрально;
- `upper_mid`: ясный thematic reveal;
- `high`: только sparse motif и мягкая palette.

Motif characters:

- `breathing`: универсальный, мягкий;
- `bell_like`: короткие редкие фразы, не на каждом треке;
- `vocal_soft`: длинные legato notes;
- `fragile`: тихие короткие fragments;
- `round`: плотнее low-mid;
- `distant`: echo/reverb oriented.

---

## 12. Проектирование гармонии

### 12.1. Route

Route описывает движение устойчивости, а не конкретные chords.

Примеры:

**Стабильное путешествие:**

```json
["home", "float", "color", "away", "suspend", "return"]
```

**Открытое, без разрешения:**

```json
["home", "color", "float", "away", "open_end"]
```

**Две волны:**

```json
["home", "color", "suspend", "away", "color", "return"]
```

**Harmonic cloud:**

```json
["float", "suspend", "color", "float", "open_end"]
```

Не используй один и тот же route, переставив только последние два элемента, если context показывает его как недавний.

### 12.2. Chord palette

Выбирай 2–5 типов, обычно 3–4.

- `open_fifth`: austere, stable;
- `sus2`: прозрачный;
- `sus4`: suspended;
- `add9`: мягко тематический;
- `quartal`: пространственный, менее традиционный;
- `minor6`: тёплый modal color;
- `open_seventh`: неразрешённость;
- `dyad_pedal`: очень разреженный;
- `cluster_high`: редкая светящаяся окраска;
- `omit_third`: ambiguous.

Хорошие наборы:

```json
["open_fifth", "sus2", "quartal"]
```

```json
["sus2", "add9", "minor6", "open_seventh"]
```

```json
["dyad_pedal", "quartal", "cluster_high", "omit_third"]
```

Не выбирай `cluster_high` + `open_seventh` + `minor6` без базового open/sus voicing: гармония может стать слишком насыщенной.

### 12.3. Pedal policy

- `tonic`: очень устойчиво; использовать реже для разнообразия;
- `mostly_tonic`: основной безопасный вариант;
- `sectional`: хорошо для разных сцен;
- `wandering`: для through-composed;
- `none`: только когда low pad/drone всё равно создаёт центр.

### 12.4. Harmonic motion

- `0.05..0.18`: очень длинные поля;
- `0.19..0.35`: основной ambient range;
- `0.36..0.55`: заметное развитие;
- `0.56..0.75`: редкое использование, преимущественно cosmic pulse.

### 12.5. Color note

Обычный диапазон `0.00..0.06`. Значения до `0.12` допустимы только при высоком `surprise`, но не обязательны.

Не используй color note в каждом треке. `modal_color` как signature event уже делает эту особенность центральной.

---

## 13. Проектирование pulse

### 13.1. Выбор family

- `none`: полноценный beatless;
- `sparse_8`: самый нейтральный, поэтому быстро переиспользуется;
- `euclidean_3_8`: мягкая регулярность;
- `euclidean_5_13`: длинный цикл, хороший источник развития;
- `asymmetric_7`: ненавязчивая несимметрия;
- `broken_arpeggio`: больше melodic-harmonic interaction;
- `long_short_cycle`: органическое ощущение дыхания;
- `offbeat_echo`: delay-oriented;
- `free_low_trigger`: без фиксированного groove.

### 13.2. Mutation rate

- `0.00..0.08`: почти стабильный pattern;
- `0.09..0.18`: основной диапазон;
- `0.19..0.28`: активно меняющийся;
- `0.29..0.35`: только для коротких active sections.

### 13.3. Humanize и swing

- humanize `10..30 ms` обычно достаточно;
- `30..45 ms` для organic/free feel;
- swing `0.00..0.05` основной диапазон;
- выше `0.08` применять редко;
- не использовать swing с `free_low_trigger` как средство «оживления» — там уже нет жёсткой сетки.

### 13.4. Section pulse actions

Хорошая драматургия:

```text
absent → sparse → asymmetric → broken_arpeggio → fade
```

Или:

```text
sparse → base → dissolve → absent → sparse
```

Не ставь `base` во всех средних секциях.

---

## 14. Выбор палитры

### `warm_glass`

Тёплая, ясная, универсальная. Не используй её по умолчанию для каждого мелодического трека.

### `dark_orbit`

Тёмный low-mid, глубокий drone, меньше shimmer. Хорошо после luminous track.

### `breathing_air`

Воздушные noise/breath компоненты, длинные атаки. Хорошо для organic space и delicate melody.

### `soft_mineral`

Слабая inharmonicity и минеральные high partials. Требует умеренной brightness.

### `distant_signal`

Band-limited, delay-oriented, более «сигнальный» характер. Хорошо для sparse pulse и false return.

### `deep_organic`

Тёплые low mids, медленные irregular movements. Хорошо для long theme-and-echo и harmonic cloud.

### `variation`

Используй `0..3` как устойчивый вариант внутри family. Не выбирай variation случайно, когда context показывает недавний тот же family+variation.

### Role overrides

Override нужен для конкретной художественной причины:

- оставить family, но сделать melody более breath-like;
- заменить слишком похожий pad;
- изменить texture для signature event.

Не используй два overrides в каждом треке. Ноль или один override — нормальный вариант.

---

## 15. Выбор signature event

Выбирай событие, которое поддерживает форму.

| Event | Когда использовать |
|---|---|
| `harmonic_freeze` | нужно ощущение остановки без почти полного исчезновения |
| `near_silence` | dramatic interruption в длинном треке |
| `register_lift` | постепенное облегчение/просветление |
| `pulse_dissolve` | ритм должен распасться, а не просто выключиться |
| `motif_reveal` | тема должна долго оставаться скрытой |
| `modal_color` | один редкий гармонический оттенок |
| `drone_change` | смена опоры при сохранении общей texture |
| `false_return` | форма возвращения должна быть неоднозначной |
| `space_bloom` | пространственный climax без роста onset density |
| `texture_exposure` | нужно показать фон как самостоятельный материал |
| `none` | композиция уже имеет сильную индивидуальность |

Не создавай event только ради novelty score. `none` допустим, если форма, motif и palette уже достаточно характерны.

---

## 16. Character tags

Выбирай 1–3 совместимых tags, описывающих **акустическое поведение**, а не сюжет.

Хорошие сочетания:

- `weightless + wistful`;
- `luminous + tender + expansive`;
- `earthy + distant + serene`;
- `mysterious + nocturnal`;
- `austere + distant`;
- `restless + luminous` для редкого более активного трека.

Избегай набора из трёх tags, которые тянут параметры в разные стороны.

`editorial_note` можно использовать для человеческого описания замысла, но renderer его не интерпретирует. Поэтому все важные решения обязаны быть выражены структурными полями.

---

## 17. Редакционная политика для онлайн-радио

Одного novelty score недостаточно. Радио должно иметь узнаваемую станционную идентичность и медленную смену состояний.

### 17.1. Рекомендуемое распределение на 10 треков

- 5–6 `cosmic_pulse`;
- 4–5 `organic_space`;
- 7–8 motif-enabled;
- 2–3 beatless/nearly beatless;
- минимум 4 формы;
- минимум 4 палитры;
- один и тот же pulse family не более двух раз;
- signature event `none` допустим в 1–3 треках.

Это ориентир, не жёсткая квота. Контекст последних треков важнее абсолютного счётчика.

### 17.2. Контраст соседних треков

Соседняя пара должна различаться минимум по четырём axes. Особенно полезны контрасты:

- ритмический → beatless;
- тёмный low-mid → воздушный upper-mid;
- theme-and-echo → through-composed;
- warm glass → dark orbit / breathing air;
- home cadence → open/fade unresolved;
- melody reveal → texture exposure.

Не ставь подряд два трека, где:

- одинаковые form и palette;
- одинаковый root/mode;
- одинаковый pulse family;
- обе темы имеют восходящий triadic contour;
- обе кульминации основаны на `space_bloom`.

### 17.3. Пример часового блока

```text
1. спокойный organic_space / theme_and_echo
2. cosmic_pulse / asymmetric_7 / умеренный подъём
3. harmonic_cloud / beatless
4. melodic orbit_return / motif_reveal
5. dark through_composed / sparse pulse
6. breathing_air / texture_exposure / мягкое завершение
```

Не делай каждый час одинаковой дугой «тихо → ритмично → пик → тихо». Варьируй порядок, сохраняя отсутствие резких переходов.

### 17.4. Повтор готового трека

Novelty подсистема предотвращает сходство новых планов, но не управляет повторным воспроизведением уже готового файла. Scheduler должен отдельно запрещать повтор того же `track_id` в установленном временном окне.

---

## 18. Обработка ошибок

### `INVALID_CONFIG` / exit 2

Исправь только указанные поля. Не перестраивай весь замысел, если ошибка синтаксическая или диапазонная.

Типичные причины:

- сумма section weights вне допуска;
- motif arrays разной длины;
- несовместимая form/section sequence;
- pulse family не разрешён profile;
- color probability выше `surprise × 0.30`;
- signature event не имеет нужной секции.

### `FORM_RULE_VIOLATION`

Сначала исправь roles/actions/energy curve. Новый seed не поможет.

### `MOTIF_*`

- `MOTIF_TOO_DENSE`: снизь melodic_presence, убери diminution или увеличь durations;
- `MOTIF_NOT_VARIATED`: добавь fragment/answer/transpose/augmentation;
- `MOTIF_HARMONIC_FIT_LOW`: выбери `chord_tones` или более простой contour;
- `MOTIF_REGISTER_COLLISION`: смени register или palette/pad focus;
- `MOTIF_REVEALED_TOO_EARLY`: убери `full` из ранней section.

### `PULSE_TOO_STATIC`

Измени pulse actions или увеличь mutation. Не увеличивай только humanize.

### `NOVELTY_REJECTED` / exit 11

Смотри `hard_conflicts` и `axis_similarity`.

Порядок исправления:

1. устранить hard conflict;
2. сменить form или palette;
3. сменить pulse principle;
4. создать новый motif contour/rhythm;
5. изменить harmony route;
6. только затем изменить root/mode или seed.

### Render/FFmpeg/QA failure

Это техническая ошибка, если config ранее прошёл `evaluate`. Не заменяй музыкальную идею автоматически. Сохрани config, передай diagnostics разработчику или повтори по политике scheduler после устранения инфраструктурной причины.

### `busy`

Сохрани выбранный config без изменения и повтори позднее. Не запускай параллельный renderer.

---

## 19. Пример state machine агента

```text
START
  │
  ├─ call context
  │    └─ failure → use empty context only when policy explicitly allows
  │
  ├─ create candidates A/B/C
  │
  ├─ evaluate A/B/C
  │    ├─ invalid → repair that candidate once
  │    ├─ novelty reject → redesign major axis
  │    └─ acceptable → add to eligible set
  │
  ├─ eligible set empty?
  │    ├─ yes → create one new candidate from context recommendations
  │    └─ no
  │
  ├─ choose coherent candidate
  │
  ├─ generate --enforce-novelty
  │    ├─ ready → enqueue
  │    ├─ busy → preserve config and retry by scheduler
  │    ├─ novelty reject due changed history → re-run context/evaluate
  │    └─ technical error → diagnostics path
  │
  ├─ wait for actual playback event from radio scheduler
  │
  └─ history record → END
```

Не выполнять бесконечный цикл candidate generation. Нормальная граница — до 4–5 оценённых кандидатов на один будущий трек. После этого лучше выбрать допустимый coherent candidate, чем бесконечно максимизировать novelty.

---

## 20. Рекомендуемый system prompt для агента

Ниже — шаблон, который можно использовать как системную инструкцию музыкальному агенту. Runtime-оркестратор должен отдельно передавать `context`, требуемую длительность и место трека в блоке.

```text
Ты — музыкальный редактор генеративной ambient-радиостанции.
Твоя задача — создать composition blueprint schema_version=2 для ambientgen.

Сохраняй жанр: медленная modal ambient / space music / restrained psybient,
мягкие транзиенты, длинные envelope, низкая событийность, отсутствие
постоянного lead и стандартного drum groove.

Не копируй узнаваемые мелодии, структуры или названия существующих записей.
Не выдавай Csound-код, shell-команды, URL, пути или частоты в Hz.

Используй recent context и соблюдай cooldowns. Создавай цельную музыкальную
идею, а не случайную комбинацию редких значений. Важные решения выражай
только полями JSON; editorial_note является metadata.

Мотив должен быть коротким, узнаваемым, разреженным и иметь минимум одну
вариацию. Между фразами должны быть большие паузы. Signature event — не более
одного и только совместимый с формой.

Перед финализацией проверь:
- JSON соответствует composition.v2.schema.json;
- section weights близки к 1.0;
- form rules выполнены;
- motif и melody actions согласованы;
- rhythm совместим с profile;
- color probability не выше surprise × 0.30;
- кандидат отличается от последних треков минимум по четырём axes.

Возвращай только один JSON-объект без markdown и комментариев.
```

Для генерации трёх кандидатов orchestrator может выполнить этот prompt три раза с разными редакционными направлениями: thematic, spatial, rhythmic. Не проси один вызов вернуть три объекта, если downstream ожидает ровно один config.

---

## 21. Шаблон задания агенту на один кандидат

```text
Контекст эфира:
<JSON from ambientgen context>

Позиция в блоке:
- предыдущий трек: тёмный, ритмический, cosmic_pulse;
- следующий желаемый характер: более воздушный и мелодический, но не яркий;
- длительность: 420–480 секунд;
- novelty threshold: 0.38.

Создай один composition.v2 JSON.
Предпочти одну из рекомендованных форм и одну рекомендованную palette.
Не используй cooldown values.
Сделай мотив из 5–6 нот, melodic_presence 0.40–0.60,
с большим отсутствием в середине и изменённым возвращением.
```

Этот текст задаёт художественную цель, но все исполняемые решения всё равно должны находиться в JSON.

---

## 22. Полный пример тематического blueprint

Нормативный пример находится в `example_melodic_orbit.json`.

Ключевая идея:

- form `orbit_return`;
- ранние fragments;
- полный motif после середины;
- asymmetric pulse;
- return с augmentation;
- warm glass palette;
- signature event `motif_reveal`.

Он предназначен как образец структуры, а не как preset для постоянного повторения. При создании нового трека меняй минимум form, motif, harmony route, pulse или palette, а не только seed/title.

---

## 23. Полный пример organic blueprint

Нормативный пример находится в `example_organic_echo.json`.

Ключевая идея:

- form `theme_and_echo`;
- почти beatless organic space;
- тема появляется, исчезает на длинный промежуток и возвращается как echo;
- texture focus в середине;
- open unresolved cadence;
- deep organic palette;
- signature event `texture_exposure`.

---

## 24. Антипаттерны

### «Случайно всё»

Каждая section имеет другую palette logic, harmony action, register и pattern. Результат не имеет идентичности.

**Исправление:** одна центральная идея; варьировать 2–4 axes, остальные связывать continuity.

### «Та же форма, новые числа»

Всегда emergence → establish → peak → return с energy hill.

**Исправление:** использовать разные form rules и разные роли layer focus.

### «Мелодия всё время»

Высокий melodic_presence, full action в нескольких секциях, diminution и короткие durations.

**Исправление:** fragments, one full reveal, long silence, echo/augmentation.

### «Pulse как loop»

Один pattern звучит неизменно всю середину.

**Исправление:** section actions, accent/register mutation, dissolve, temporary absence.

### «Пространство всегда 0.95»

Каждый слой далеко, section contrast исчезает.

**Исправление:** одна более close section и один later bloom.

### «Novelty ради novelty»

Выбраны редкие несовместимые значения только ради score.

**Исправление:** coherency first, novelty second.

### «Новый seed решит сходство»

Blueprint остаётся тем же.

**Исправление:** менять creative signature axes.

### «Скрытая имитация»

В editorial note или motif зашита просьба повторить конкретную запись.

**Исправление:** описывать абстрактные тембровые, ритмические и формальные свойства; создавать оригинальный contour.

---

## 25. Финальный checklist перед `evaluate`

Проверь:

- `schema_version` равен 2;
- title не используется как управляющий параметр;
- duration соответствует числу секций;
- веса суммируются примерно в 1.0;
- форма и роли согласованы;
- section energy/brightness/motion/space действительно различаются;
- минимум два focus;
- motif присутствует тогда, когда melody actions его требуют;
- motif имеет 4–7 нот и не повторяет недавний contour/rhythm;
- transformations не только `exact`;
- melody не звучит во всех секциях;
- harmony route поддерживает форму;
- chord palette имеет open/sus основу;
- color probability допустима;
- pulse family совместима с profile;
- pulse actions меняются;
- palette не находится под cooldown;
- signature event совместим и не использовался недавно;
- кандидат отличается от предыдущего трека минимум по четырём axes;
- JSON не содержит комментариев, trailing commas, NaN или неизвестных полей.

---

## 26. Checklist после `evaluate`

Проверь:

- `status=acceptable`;
- hard conflicts пусты;
- novelty ≥ threshold;
- melody notes/minute не чрезмерны;
- motif phrases ≥2 для тематического длинного трека;
- melody silence ratio сохраняет фоновый характер;
- harmony имеет несколько degrees/voicings;
- pulse density соответствует profile;
- signature event realized;
- estimated polyphony ≤32;
- warnings понятны и допустимы;
- идея по-прежнему соответствует месту в эфирном блоке.

Только после этого запускай дорогой render.

---

## 27. Минимальный пример интеграции на Python

```python
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any


def run_json_command(args: list[str], timeout_s: int) -> tuple[int, dict[str, Any]]:
    result = subprocess.run(
        args,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"ambientgen returned invalid JSON, exit={result.returncode}"
        ) from exc
    if not isinstance(payload, dict):
        raise RuntimeError("ambientgen stdout must be one JSON object")
    return result.returncode, payload


def evaluate_candidate(config: Path, output_root: Path) -> dict[str, Any]:
    code, payload = run_json_command(
        [
            "ambientgen",
            "evaluate",
            "--config",
            str(config),
            "--output-root",
            str(output_root),
            "--history-limit",
            "24",
            "--min-novelty",
            "0.38",
        ],
        timeout_s=30,
    )
    if code == 0 and payload.get("status") in {"acceptable", "existing"}:
        return payload
    if code == 11 and payload.get("status") == "reject":
        raise ValueError(f"candidate rejected: {payload.get('novelty')}")
    raise RuntimeError(f"evaluation failed: code={code}, payload={payload}")


def generate_candidate(config: Path, output_root: Path) -> Path:
    code, payload = run_json_command(
        [
            "ambientgen",
            "generate",
            "--config",
            str(config),
            "--output-root",
            str(output_root),
            "--enforce-novelty",
            "--history-limit",
            "24",
            "--min-novelty",
            "0.38",
        ],
        timeout_s=2400,
    )
    if code == 0 and payload.get("status") == "ready":
        audio_path = Path(str(payload["audio_path"]))
        if not audio_path.is_file():
            raise RuntimeError("ready audio_path does not exist")
        return audio_path
    if payload.get("status") == "busy":
        raise RuntimeError("renderer busy; preserve config for scheduler retry")
    raise RuntimeError(f"generation failed: code={code}, payload={payload}")
```

Код является примером контракта. Очередь, retry policy и play-history event остаются ответственностью радио scheduler.

---

## 28. Критерий хорошего решения агента

Хороший blueprint можно кратко описать одной фразой, например:

> Редкая пятинотная тема впервые слышна фрагментами, затем исчезает во время длинного suspended drift и возвращается медленнее на более открытой гармонии.

При этом JSON должен однозначно выражать эту фразу через form, sections, motif, harmony, palette и signature event.

Если для объяснения композиции приходится перечислять десяток несвязанных эффектов, blueprint слишком сложен. Если объяснение всегда звучит как «постепенно становится плотнее, затем затихает», blueprint недостаточно разнообразен.
