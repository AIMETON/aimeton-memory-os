# AMOS v0.5 — план реализации (открытая техническая редакция)
02.01.2027 — проект для review, не утверждённая спецификация.

| Этап | Результат | Зависимость | Gate |
|---|---|---|---|
| P0a | Baseline и evidence matrix 12 форков | — | SHA, пути, строки, лицензии, fixtures |
| P0b | Mission Context v2 | P0a | partition, UTC, snapshot cursor, матрица доступа PASS |
| P1 | Mission Continuity Kernel | P0b | Цели, решения, обязательства, блокеры; смена LLM |
| P2 | Incremental Projection Engine | P0b | Replay equivalence, fault injection, bounded work |
| P3 | KnowledgeUnit, relations, Unknown Register | P1/P2 | Provenance, отзыв, конфликт, policy tests |
| P4 | Рецензирование, сон, CapabilityRecord | P3 | Независимая проверка навыка, изоляция holdout |
| P5 | Fractal Memory Fabric | P3/P4 | Изоляция областей, наследование, инвалидирование |
| P6 | Ablation, canary, controlled improvement | P1–P5 | Пререгистрация, репликация, rollback |

## P0
Сверить HEAD, CI, issues #36, #53, #30, #2, #70 (актуальность проверить). Не дублировать задачи. Добавить failing fixtures: frozen_holdout, offsets, late arrival, tie timestamp, cross-project, revoked policy, invalid cursor. Три первых дефекта ранее воспроизведены на синтетической SQLite; эксплуатационная утечка не установлена. Единый authorized relation до агрегации/поиска, UTC, snapshot watermark, keyset pagination. Курсор привязать к субъекту, запросу, scope, версии политики и TTL; подписывать или хранить сервером. Проверить replay, crash между commit/checkpoint, повтор запроса, смену policy. Production E0 не читать. Полный CI, независимый review, rollback.

## Исследования
Для каждого форка: commit, license, source path, line range, symbol, I/O, failure modes, test, adopt/adapt/reject/defer. Не копировать код до проверки лицензии. Реестр не считать завершённым до воспроизводимой проверки.

## Архитектурные ограничения
Первичные свидетельства не заменяются производными индексами. Отдельная SQLite на локальной FS, один writer, без WAL на NFS; граф и векторный индекс заменяемы. Событийная обработка вместо полного сканирования; миграция E0 не требуется. AMOS не авторизует исполнение. Проверять доступ до поиска и при выдаче. Консолидация создаёт кандидатов, а не автоматически утверждённые знания. Изоляция holdout от обучения.

## Приёмка
Manifest с SHA, тесты до/после, policy trace без закрытых данных, CPU/IO/latency/queue lag, ограничения, rollback, SHA256SUMS. Синтетические и разрешённые fixtures; независимая проверка. Не переходить через красный gate. Никаких изменений production без отдельного допуска.
