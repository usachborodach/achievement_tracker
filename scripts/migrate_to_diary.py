"""Миграция выгрузок timetracker.json и days.json в новый формат дневника.

Новый формат документа дня (коллекция days в MONGO_URI):
    {
        "date": datetime,
        "hours": {"10:00": {"category": "personal" | "work", "note": str}},
        "diary": str
    }

Источники (выгрузки рядом со скриптом):
  - timetracker.json — поминутные активности старого time_tracker;
  - days.json        — дневные текстовые блоки старого achievement_tracker.

Правила переноса:
  - активность попадает в час с категорией work, если она в WORK_ACTIVITIES,
    иначе — personal; текстом часа становится название активности;
  - текстовый блок из days.json дописывается в первый "свежий" час нужной
    категории: work — только в work-часы; personal_coding и home_tasks —
    в произвольные personal-часы; при нехватке свободных часов блоки одной
    категории склеиваются в одну запись (в последнюю), а не создают новых
    строк; если часов категории нет вовсе, создаётся строка 10:00 / 09:00 /
    16:00;
  - old.diary переносится в новое поле diary без изменений;
  - пустые и personal-часы без заметок в документ не пишутся.

Запуск:
    python scripts/migrate_to_diary.py           # предпросмотр -> scripts/diary.json
    python scripts/migrate_to_diary.py --apply   # запись в MongoDB (upsert по date)
"""
import argparse
import os
from datetime import datetime, timezone

from bson import json_util
from pymongo import MongoClient
from dotenv import load_dotenv

BASE_PATH = os.path.dirname(os.path.abspath(__file__))

HOURS = [
    '07:00', '08:00', '09:00', '10:00', '11:00', '12:00',
    '13:00', '14:00', '15:00', '16:00', '17:00',
    '18:00', '19:00', '20:00', '21:00', '22:00', '23:00',
]

# Активности старого time_tracker, относящиеся к работе
WORK_ACTIVITIES = {'Работал'}

# Блок старого дня: (поле, час по умолчанию при нехватке, категория)
TEXT_BLOCKS = [
    ('work', '10:00', 'work'),
    ('personal_coding', '09:00', 'personal'),
    ('home_tasks', '16:00', 'personal'),
]

# Поля старого документа, которые больше не нужны
LEGACY_FIELDS = ['personal_coding', 'work', 'home_tasks']


def load_dump(name):
    """Читает выгрузку Mongo Extended JSON и возвращает {date: doc}."""
    with open(os.path.join(BASE_PATH, name), encoding='utf-8') as f:
        docs = json_util.loads(f.read())
    result = {}
    for doc in docs:
        date = doc['date']
        if isinstance(date, dict):  # {'$date': ms} при отсутствии hook'ов
            date = datetime.fromtimestamp(date['$date'] / 1000, tz=timezone.utc)
        result[date.date()] = doc
    return result


def _pick_target(hours, category, last_placed):
    """Час для текстового блока нужной категории."""
    # сначала — свободный (без ранее перенесённого текста) час категории
    for hour in HOURS:
        if (hour in hours and hours[hour]['category'] == category
                and '\n' not in hours[hour]['note']):
            return hour
    # при нехватке — склеиваем с последней записью этой категории
    if last_placed.get(category) in hours:
        return last_placed[category]
    # если записей категории ещё не было — любой её час
    for hour in HOURS:
        if hour in hours and hours[hour]['category'] == category:
            return hour
    return None


def _place(hours, category, text, default_hour, last_placed):
    """Дописывает текстовый блок в час нужной категории, при нехватке создаёт новый."""
    target = _pick_target(hours, category, last_placed)
    if target is None:
        target = default_hour if default_hour not in hours else \
            next((h for h in HOURS if h not in hours), default_hour)
    if target in hours:
        hours[target]['note'] += '\n' + text
        # категория строки определяется переносимым текстом
        hours[target]['category'] = category
    else:
        hours[target] = {'category': category, 'note': text}
    last_placed[category] = target


def build_day(date_obj, tt_doc, old_doc):
    """Собирает документ дня в новом формате из двух источников."""
    hours = {}
    for hour in HOURS:
        activity = ((tt_doc or {}).get('hours') or {}).get(hour)
        activity = (activity or '').strip()
        if not activity:
            continue
        category = 'work' if activity in WORK_ACTIVITIES else 'personal'
        hours[hour] = {'category': category, 'note': activity}

    old_doc = old_doc or {}
    last_placed = {}
    for field, default_hour, category in TEXT_BLOCKS:
        text = (old_doc.get(field) or '').strip()
        if not text:
            continue
        _place(hours, category, text, default_hour, last_placed)

    return {
        'date': datetime(date_obj.year, date_obj.month, date_obj.day),
        'hours': {h: hours[h] for h in HOURS if h in hours},
        'diary': (old_doc.get('diary') or '').strip(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true',
                        help='записать результат в MongoDB вместо предпросмотра')
    parser.add_argument('--out', default='diary.json',
                        help='файл предпросмотра (по умолчанию diary.json)')
    args = parser.parse_args()

    tt_days = load_dump('timetracker.json')
    old_days = load_dump('days.json')

    all_dates = sorted(set(tt_days) | set(old_days))
    new_days = [build_day(d, tt_days.get(d), old_days.get(d)) for d in all_dates]

    print(f"Дней всего: {len(new_days)} "
          f"(из time_tracker: {len(tt_days)}, из старых дней: {len(old_days)}, "
          f"только старые: {len(set(old_days) - set(tt_days))})")
    filled = sum(1 for day in new_days if day['hours'] or day['diary'])
    print(f"Непустых дней: {filled}")

    if not args.apply:
        out_path = os.path.join(BASE_PATH, args.out)
        with open(out_path, 'w', encoding='utf-8') as f:
            f.write(json_util.dumps(new_days, ensure_ascii=False, indent=4))
        print(f"Предпросмотр записан в {out_path}")
        return

    load_dotenv(os.path.join(BASE_PATH, '..', '.env'))
    client = MongoClient(os.getenv('MONGO_URI', 'mongodb://localhost:27017/achievements'))
    db = client.get_database()
    for day in new_days:
        db.days.update_one(
            {'date': day['date']},
            {
                '$set': {'hours': day['hours'], 'diary': day['diary']},
                '$unset': {field: '' for field in LEGACY_FIELDS},
            },
            upsert=True,
        )
    print(f"Записано дней: {len(new_days)} в {os.getenv('MONGO_URI', 'achievements')}")
    client.close()


if __name__ == '__main__':
    main()
