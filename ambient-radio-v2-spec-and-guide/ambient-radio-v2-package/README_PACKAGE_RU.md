# Пакет спецификации `ambientgen` v2

Содержимое:

1. `SPEC_V1_BASELINE_RU.md` — исходная спецификация демо v1.
2. `SPEC_AMBIENTGEN_V2_RU.md` — нормативная спецификация расширения v2 для кодинг-агента.
3. `GUIDE_AGENT_USER_RU.md` — эксплуатационный гайд для автономного музыкального агента.
4. `composition.v2.schema.json` — машинная JSON Schema Draft 2020-12.
5. `example_melodic_orbit.json` — пример мелодического `orbit_return`.
6. `example_organic_echo.json` — пример почти beatless `theme_and_echo`.

## Что передать кодинг-агенту

Передать весь каталог. Попросить:

- считать `SPEC_V1_BASELINE_RU.md` базовым контрактом текущего MVP;
- реализовать `SPEC_AMBIENTGEN_V2_RU.md` как обратно совместимое расширение;
- установить schema в `schemas/composition.v2.schema.json`;
- разместить agent guide в `docs/agent-user-guide-ru.md`;
- использовать два JSON-примера как integration/listening fixtures, а не постоянные presets;
- сначала зафиксировать v1 regression tests, затем добавлять v2 по порядку из раздела 29.

## Быстрая проверка после реализации

```bash
ambientgen validate \
  --config example_melodic_orbit.json

ambientgen evaluate \
  --config example_melodic_orbit.json \
  --output-root ./var

ambientgen generate \
  --config example_melodic_orbit.json \
  --output-root ./var \
  --enforce-novelty
```

Затем аналогично проверить `example_organic_echo.json`.

## Нормативность

При конфликте документов:

1. требования безопасности и ресурсные ограничения v1 сохраняются;
2. явные изменения v2 имеют приоритет для `schema_version: 2`;
3. `composition.v2.schema.json` имеет приоритет по структуре JSON;
4. семантические межполевые правила находятся в разделе 7 спецификации v2;
5. guide не изменяет runtime-контракт, а описывает правильное использование.
