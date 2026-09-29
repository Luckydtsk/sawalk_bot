from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ConversationHandler,
    MessageHandler,
    filters,
)

from bot.handlers.admin import (
    cancel_admin_message,
    cancel_bereal,
    bereal_need_photo_and_caption,
    input_admin_message,
    input_bereal_conditions,
    resync_pending_answers,
    send_bereal_to_captain,
    send_message_to_captain,
)
from bot.handlers.auth import cancel, input_team_name, input_team_password, login
from bot.handlers.health import health
from bot.handlers.puzzle import (
    button_back,
    button_callback_handler,
    button_graffiti_click,
    button_puzzle_click,
    button_puzzle_contributor_click,
    handle_photo_with_caption,
    handle_pending_puzzle,
    handle_sent_puzzle,
    handle_text_without_photo,
    handle_unsupported_answer_media,
    load_puzzle_click,
)
from bot.handlers.start import start
from bot.handlers.team import handle_photo_without_caption, logout, send_bereal_from_team
from bot.states.fsm_states import (
    WAITING_ADMIN_MESSAGE,
    WAITING_BEREAL_CONDITIONS,
    WAITING_TEAM_PASSWORD,
    WAITING_TEAM_TITLE,
)


def register_handlers(app: Application) -> None:
    login_conv_handler = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^Авторизоваться$"), login)],
        states={
            WAITING_TEAM_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, input_team_name)],
            WAITING_TEAM_PASSWORD: [MessageHandler(filters.TEXT & ~filters.COMMAND, input_team_password)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    send_message_conv_handler = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^Отправить сообщение капитанам$"), send_message_to_captain)],
        states={WAITING_ADMIN_MESSAGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, input_admin_message)]},
        fallbacks=[CommandHandler("cancel_am", cancel_admin_message)],
    )

    send_bereal_conv_handler = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^Отправить бирил$"), input_bereal_conditions)],
        states={
            WAITING_BEREAL_CONDITIONS: [
                MessageHandler(filters.PHOTO & filters.Caption() & ~filters.COMMAND, send_bereal_to_captain),
                MessageHandler(filters.PHOTO & ~filters.COMMAND, bereal_need_photo_and_caption),
                MessageHandler(~filters.COMMAND, bereal_need_photo_and_caption),
            ]
        },
        fallbacks=[CommandHandler("cancel_br", cancel_bereal)],
    )

    app.add_handler(CallbackQueryHandler(button_callback_handler))
    app.add_handler(login_conv_handler)
    app.add_handler(send_message_conv_handler)
    app.add_handler(send_bereal_conv_handler)
    app.add_handler(MessageHandler(filters.Regex("^Непроверенные ответы$"), resync_pending_answers))

    app.add_handler(CommandHandler("logout", logout))
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("health", health))

    app.add_handler(MessageHandler(filters.Regex("^(Граффити|Тренажеры)$"), button_graffiti_click))
    app.add_handler(MessageHandler(filters.Regex("Выйти из аккаунта команды"), logout))
    app.add_handler(MessageHandler(filters.Regex("⏳"), handle_pending_puzzle))
    app.add_handler(MessageHandler(filters.Regex("✅"), handle_sent_puzzle))
    app.add_handler(MessageHandler(filters.PHOTO & ~filters.Caption(), handle_photo_without_caption))
    app.add_handler(MessageHandler(filters.PHOTO & filters.Caption(), handle_photo_with_caption))
    app.add_handler(
        MessageHandler(
            ~filters.COMMAND & ~filters.PHOTO & ~filters.TEXT,
            handle_unsupported_answer_media,
        )
    )
    app.add_handler(MessageHandler(filters.Regex("^БИРИЛ$"), send_bereal_from_team))
    app.add_handler(MessageHandler(filters.Regex("❌"), load_puzzle_click))
    app.add_handler(MessageHandler(filters.Regex("Назад"), button_back))
    app.add_handler(MessageHandler(filters.Regex("Загадки от партнёров"), button_puzzle_contributor_click))
    app.add_handler(MessageHandler(filters.Regex("^Загадки$"), button_puzzle_click))
    app.add_handler(MessageHandler(filters.TEXT, handle_text_without_photo))