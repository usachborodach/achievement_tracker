import logging
from datetime import datetime

from flask_login import UserMixin

from .extensions import get_db

logger = logging.getLogger(__name__)

HOURS = [
    '07:00', '08:00', '09:00', '10:00', '11:00', '12:00',
    '13:00', '14:00', '15:00', '16:00', '17:00',
    '18:00', '19:00', '20:00', '21:00', '22:00', '23:00',
]


class User(UserMixin):
    def __init__(self, username: str):
        self.id = username


def days_collection():
    return get_db().days


def get_or_create_day(date_obj):
    """Возвращает документ дня, создавая его при отсутствии."""
    date_datetime = datetime(date_obj.year, date_obj.month, date_obj.day)
    doc = days_collection().find_one({'date': date_datetime})
    if doc is None:
        doc = {
            'date': date_datetime,
            'hours': {},
            'diary': '',
        }
        days_collection().insert_one(doc)
        logger.info("Created new day record for %s", date_obj)
    return doc


def update_day_hour(date_obj, hour: str, category: str, note: str) -> bool:
    """Сохраняет запись за час. Пустую personal-запись удаляет из документа."""
    if hour not in HOURS:
        raise ValueError(f"Unknown hour: {hour}")

    date_datetime = datetime(date_obj.year, date_obj.month, date_obj.day)
    key = f'hours.{hour}'

    if not note and category == 'personal':
        days_collection().update_one(
            {'date': date_datetime},
            {'$unset': {key: ''}},
            upsert=True,
        )
        return True

    days_collection().update_one(
        {'date': date_datetime},
        {'$set': {key: {'category': category, 'note': note}}},
        upsert=True,
    )
    return True


def update_day_diary(date_obj, text: str) -> bool:
    date_datetime = datetime(date_obj.year, date_obj.month, date_obj.day)
    days_collection().update_one(
        {'date': date_datetime},
        {'$set': {'diary': text}},
        upsert=True,
    )
    return True
