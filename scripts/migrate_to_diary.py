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
  - записями считаются строки, начинающиеся с «-» (как в yaml-списке);
    записи полей work / personal_coding / home_tasks в рамках своей категории
    перемешиваются и случайно, но равномерно раскладываются по часам этой
    категории, приклеиваясь к записям time_tracker; часы «Спал» не
    используются;
  - если подходящих часов не хватает, записи склеиваются по несколько
    в один час; если часов категории нет вовсе, создаются строки
    10:00 / 09:00 / 16:00;
  - old.diary целиком переносится в новое поле diary и нигде не
    перемешивается;
  - пустые и personal-часы без заметок в документ не пишутся.

Случайность детерминирована: зерно = дата, повторные запуски дают
одинаковый результат.

Запуск:
    python scripts/migrate_to_diary.py           # предпросмотр -> scripts/diary.json
    python scripts/migrate_to_diary.py --apply   # запись в MongoDB (upsert по date)
"""
import argparse
import os
import random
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

# Активность-заглушка, к которой тексты не приклеиваются
SLEEP_ACTIVITY = 'Спал'

# Блок старого дня: (поле, категория, час по умолчанию при нехватке)
TEXT_BLOCKS = [
    ('work', 'work', '10:00'),
    ('personal_coding', 'personal', '09:00'),
    ('home_tasks', 'personal', '16:00'),
]

# Час по умолчанию для каждой категории (при создании новых строк)
TEXT_DEFAULTS = {'work': ['10:00'], 'personal': ['09:00', '16:00']}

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


def _split_records(text):
    """Разбивает текстовое поле дня на записи — строки, начинающиеся с '-'
    (как элементы yaml-списка); строка без '-' продолжает предыдущую запись."""
    records = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith('-') or not records:
            records.append(line)
        else:
            records[-1] += '\n' + line
    return records


def _spread(hours, activities, category, records, rng):
    """Случайно и равномерно раскладывает записи по часам категории.

    records — список отдельных записей («- …» строки); записи приклеиваются
    к записям time_tracker, часы «Спал» пропускаются; при нехватке часов
    записи склеиваются по несколько в один час, а если часов категории
    нет — создаются новые.
    """
    pool = [h for h in HOURS
            if h in hours and hours[h]['category'] == category
            and activities.get(h) != SLEEP_ACTIVITY]
    rng.shuffle(pool)

    slots = pool
    if len(records) > len(pool):
        # не хватает — добавляем полностью пустые часы, дефолты блоков в приоритете
        spare = [h for h in HOURS if h not in hours]
        for dh in TEXT_DEFAULTS.get(category, []):
            if dh in hours or dh in pool:
                continue
            if dh in spare:
                spare.remove(dh)
            spare.insert(0, dh)
        slots = pool + spare[:len(records) - len(pool)]

    if not slots:
        # совсем край: все часы заняты — берём не-«Спал» любой категории,
        # категория строки станет нужной (см. ниже)
        slots = [h for h in HOURS if activities.get(h) != SLEEP_ACTIVITY] or [HOURS[0]]

    for i, text in enumerate(records):
        hour = slots[i % len(slots)]
        if hour in hours:
            hours[hour]['note'] += '\n' + text
            # категория строки определяется переносимым текстом
            hours[hour]['category'] = category
        else:
            hours[hour] = {'category': category, 'note': text}


def build_day(date_obj, tt_doc, old_doc):
    """Собирает документ дня в новом формате из двух источников."""
    hours = {}
    activities = {}
    for hour in HOURS:
        activity = ((tt_doc or {}).get('hours') or {}).get(hour)
        activity = (activity or '').strip()
        if not activity:
            continue
        activities[hour] = activity
        category = 'work' if activity in WORK_ACTIVITIES else 'personal'
        hours[hour] = {'category': category, 'note': activity}

    rng = random.Random(date_obj.isoformat())
    old_doc = old_doc or {}
    records_by_category = {}
    for field, category, _default in TEXT_BLOCKS:
        text = (old_doc.get(field) or '').strip()
        if text:
            records_by_category.setdefault(category, []).extend(_split_records(text))

    for category, records in records_by_category.items():
        rng.shuffle(records)
        _spread(hours, activities, category, records, rng)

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
