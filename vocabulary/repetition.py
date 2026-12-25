from contextlib import closing

from db_Vocabulary import get_conn
from word_review import update_easy_factor
from words import add_word


def update_word(word, last_res, user_id):
    with closing(get_conn()) as conn, conn:
        if update_easy_factor(conn, user_id, word, last_res):
            return
        if conn.execute("SELECT 1 FROM cards WHERE user_id=? AND word=?", (user_id, word)).fetchone():
            return  # Скрытая карточка.
    add_word(word, user_id)
    with closing(get_conn()) as conn, conn:
        update_easy_factor(conn, user_id, word, last_res)
