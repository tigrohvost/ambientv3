# AmbientGen v2: implementation notes

В исходном каталоге не было существующей реализации v1 — только нормативные документы и JSON Schema. Поэтому сохранить byte-identical PCM/track_id неизвестной прежней программы невозможно. Реализованный v1 path следует SPEC_V1_BASELINE_RU.md, изолирован от v2 и имеет собственный префикс ar1.

Явные решения для демо:

- канонический ready-формат остаётся FLAC 48 kHz, MP3 создаётся отдельным экспортом и не участвует в track_id;
- три полноразмерных demo blueprint имеют длительность 180 секунд по прямому запросу пользователя, хотя guide рекомендует 300–600 секунд для постоянного радиоэфира;
- Csound использует только стандартные opcodes и общий FX bus; source events не загружают внешние ресурсы;
- human listening остаётся ручной процедурой, автоматический QA не объявляется заменой прослушивания;
- context, novelty и history сравнивают creative signatures, а не PCM.

Публичный CLI и runtime layout соответствуют обеим спецификациям. Встроенный composer v2 разделён на section, harmony, motif, rhythm, palette, signature, QA и novelty modules.

