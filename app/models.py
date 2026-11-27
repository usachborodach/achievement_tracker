import logging
from datetime import datetime

from flask_login import UserMixin
from flask import current_app

from .extensions import get_db

logger = logging.getLogger(__name__)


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
            'personal_coding': '',
            'work': '',
            'home_tasks': '',
            'diary': '',
        }
        days_collection().insert_one(doc)
        logger.info("Created new day record for %s", date_obj)
    return doc


def get_timetracker_day(date_obj):
    """Возвращает документ дня из базы тайм-трекера (или None)."""
    date_datetime = datetime(date_obj.year, date_obj.month, date_obj.day)
    db = get_db(current_app.config['TIMETRACKER_DB'])
    return db.days.find_one({'date': date_datetime})


def update_day_category(date_obj, category: str, text: str) -> bool:
    date_datetime = datetime(date_obj.year, date_obj.month, date_obj.day)
    result = days_collection().update_one(
        {'date': date_datetime},
        {'$set': {category: text}},
    )
    if result.matched_count == 0:
        get_or_create_day(date_obj)
        days_collection().update_one(
            {'date': date_datetime},
            {'$set': {category: text}},
        )
    return True