from telegram import ReplyKeyboardMarkup

def get_keyboard_after_login_logout() -> ReplyKeyboardMarkup:
    keyboard = [
    ['Авторизоваться']
    ]

    return ReplyKeyboardMarkup(
        keyboard=keyboard,
        resize_keyboard=True,
        one_time_keyboard=True
    )