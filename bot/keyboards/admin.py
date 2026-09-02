from telegram import ReplyKeyboardMarkup


def get_admin_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            ["Отправить бирил", "Отправить сообщение капитанам"],
            ["Непроверенные ответы"],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
    )
