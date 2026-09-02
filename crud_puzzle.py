from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from dotenv import load_dotenv

from domain.models import Puzzle

import pandas as pd

import os

def add_puzzles():
    """
    Метод для добавления загадок в БД
    :return:
    """
    load_dotenv()

    engine = create_engine(os.getenv('CONNECTION_STRING_SYNC'))
    session = sessionmaker(bind=engine)
    df = pd.read_excel('/Users/nikita/Desktop/vcs/Sawalk/Загадки.xlsx')

    # Используется синхронное подключение, так как это просто скрипт для заполнения БД до начала савка
    with session() as session:
        for index, row in df.iterrows():
            # Каждая строка из excel выглядит как номер [номер строки, текст загадки, подсказка, ответ]
            data = row.tolist()
            text = data[1]
            hint = data[2]
            answer = data[3]
            puzzle_number = data[4]
            is_hint_contains_photo = data[5]
            is_hint_contains_text = data[6]
            is_contributor = data[7]
            is_graffiti = data[8]
            is_bereal = data[9]
            weight = data[10]

            puzzle = Puzzle(
                text=text,
                answer=answer,
                hint_text=hint,
                puzzle_number=puzzle_number,
                is_hint_contains_photo=is_hint_contains_photo,
                is_hint_contains_text=is_hint_contains_text,
                is_contributor=is_contributor,
                is_graffiti=is_graffiti,
                is_bereal=is_bereal,
                weight=weight)

            session.add(puzzle)
        session.commit()

    print('Загадки были добавлены')

if __name__ == '__main__':
    add_puzzles()
