import os
from pymongo import MongoClient
from bson import json_util

client = MongoClient()
db = client['tracker']
collection = db['days']
cursor = collection.find({})
documents = list(cursor)

base_path = os.path.dirname(__file__)
os.chdir(base_path)
with open('timetracker.json', 'w') as file:
    json_str = json_util.dumps(
        documents, 
        ensure_ascii=False, 
        indent=4
    )
    file.write(json_str)

client.close()