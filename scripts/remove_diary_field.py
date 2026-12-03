"""Удаляет поле diary из всех документов дней."""
import os

from dotenv import load_dotenv
from pymongo import MongoClient

BASE_PATH = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_PATH, '..', '.env'))

client = MongoClient(os.getenv('MONGO_URI', 'mongodb://localhost:27017/achievements'))
db = client.get_database()
result = db.days.update_many({}, {'$unset': {'diary': ''}})

print(f"Поле diary удалено из {result.modified_count} документов")

client.close()
