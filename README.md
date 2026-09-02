# План рефакторинга

Цель: оставить в корневом `main.py` только точку входа, а всю прикладную логику перенести в `bot/`.

## Целевая структура проекта

```text
Sawalk/
├── bot/
│   ├── __init__.py
│   ├── app.py
│   ├── config.py
│   ├── logging.py
│   ├── handlers/
│   │   ├── __init__.py
│   │   ├── team.py
│   │   ├── admin.py
│   │   ├── puzzle.py
│   │   └── system.py
│   ├── keyboards/
│   │   ├── __init__.py
│   │   ├── team.py
│   │   ├── admin.py
│   │   └── common.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── auth_service.py
│   │   ├── puzzle_service.py
│   │   ├── statistics_service.py
│   │   └── media_group_service.py
│   ├── repository/
│   │   ├── __init__.py
│   │   ├── team_repository.py
│   │   ├── puzzle_repository.py
│   │   └── statistics_repository.py
│   ├── factories/
│   │   ├── __init__.py
│   │   ├── puzzle_factory.py
│   │   └── action_factory.py
│   ├── states/
│   │   ├── __init__.py
│   │   └── fsm_states.py
│   └── texts/
│       ├── __init__.py
│       ├── messages.py
│       └── errors.py
├── domain/
├── migrations/
├── services/                      # можно постепенно мигрировать в bot/services
├── repositories/                  # можно постепенно мигрировать в bot/repository
├── main.py                        # только запуск приложения
├── requirements.txt
└── README.md
```

## Что должно быть в каждой папке

- `bot/app.py`: сборка приложения (инициализация бота, роутеров, зависимостей, запуск polling/webhook).
- `bot/config.py`: все настройки через `pydantic-settings` (токен, DB URL, лимиты, feature flags, constants).
- `bot/logging.py`: единая настройка логирования.
- `bot/handlers/`: только обработчики Telegram-событий, без бизнес-логики и SQL.
- `bot/keyboards/`: генерация клавиатур и callback-data.
- `bot/services/`: бизнес-логика (авторизация команды, выдача загадок, статистика, валидации, правила игры).
- `bot/repository/`: слой доступа к данным (SQLAlchemy/ORM запросы).
- `bot/factories/`: фабрики для выбора стратегии по типу загадки/действию вместо больших `if/elif`.
- `bot/states/`: FSM-состояния (`WAITING_*`) и связанные вспомогательные структуры.
- `bot/texts/`: все сообщения бота, шаблоны текстов, ошибки.

## Рекомендуемый порядок переноса из `main.py`

1. Вынести константы и env-переменные в `bot/config.py`.
2. Вынести состояния FSM в `bot/states/fsm_states.py`.
3. Вынести тексты в `bot/texts/messages.py` и `bot/texts/errors.py`.
4. Перенести клавиатуры в `bot/keyboards/*`.
5. Перенести бизнес-логику в `bot/services/*`.
6. Перенести работу с БД в `bot/repository/*`.
7. Разбить обработчики на `bot/handlers/*`.
8. Подключить фабрики (`bot/factories/*`) для ветвлений по типам загадок/действий.
9. Оставить в `main.py` только запуск:
   - загрузка конфига;
   - настройка логирования;
   - создание app через `bot.app`;
   - `run_polling()`/`run()`.

## Критерий завершения рефакторинга

- В `main.py` нет бизнес-логики.
- Любой сценарий пользователя покрыт `handler -> service -> repository`.
- Все тексты и константы вынесены из кода обработчиков.
- Добавление нового типа загадки делается через новую стратегию/фабрику, без роста вложенности `if`.
