from telegram import ReplyKeyboardMarkup


def get_menu_buttons(buttons: list) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=buttons,
        resize_keyboard=True,
        one_time_keyboard=False,
    )
