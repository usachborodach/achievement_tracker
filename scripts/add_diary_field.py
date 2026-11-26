"""Добавляет поле diary пустой строкой в документы дней, где его нет."""
import os
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()
client = MongoClient(os.getenv('MONGO_URI', 'mongodb://localhost:27017/achievements'))
db = client.get_database()
result = db.days.update_many(
    {'diary': {'$exists': False}},
    {'$set': {'diary': ''}},
)
print(f"Обновлено документов: {result.modified_count}")
client.close()
