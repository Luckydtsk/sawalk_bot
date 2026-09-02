from telegram import ReplyKeyboardMarkup

def get_menu_buttons(buttons: list):
    """_summary_
    Метод для создания меню команды
    Returns:
        _type_: _description_
    """
    return ReplyKeyboardMarkup(
        buttons,
        resize_keyboard=True,
        one_time_keyboard=False
    )