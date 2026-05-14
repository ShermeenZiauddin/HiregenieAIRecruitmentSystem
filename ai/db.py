# db.py
import json
import datetime
from pymongo import MongoClient
import redis
import os

# MongoDB Setup
uri = os.getenv("MONGODB_URI")
mongo_client = MongoClient(uri)

mongo_db = mongo_client["resume_cache"]
mongo_collection = mongo_db["parsed_resumes"]

def save_to_mongo(resume_id, parsed_data):
    mongo_collection.update_one(
        {"resume_id": resume_id},
        {"$set": {"parsed_data": parsed_data, "last_updated": datetime.datetime.utcnow()}},
        upsert=True
    )

def load_from_mongo(resume_id):
    doc = mongo_collection.find_one({"resume_id": resume_id})
    return doc["parsed_data"] if doc else None


# Redis Setup
# redis_client = redis.Redis(
#     host=os.getenv("REDIS_HOST"),
#     port=os.getenv("REDIS_PORT"),
#     decode_responses=True,
#     username=os.getenv("REDIS_USERNAME"),
#     password=os.getenv("REDIS_PASSWORD"),
# )

redis_client = redis.from_url(
    os.getenv("REDIS_URL"),
    decode_responses=True,
)

def save_to_redis(resume_id, parsed_data, ttl=3600):
    redis_client.setex(f"resume:{resume_id}", ttl, json.dumps(parsed_data))

def load_from_redis(resume_id):
    data = redis_client.get(f"resume:{resume_id}")
    return json.loads(data) if data else None


# Helper to validate cached data
def is_valid_parsed_data(data):
    required_keys = ["skills", "work_output", "education"]
    if not data:
        return False
    for key in required_keys:
        if key not in data or data[key] in (None, [], {}):
            return False
    return True


# Unified cache layer with validation
def get_parsed_resume(resume_id, parse_function):
    """
    1. Try Redis
    2. Then MongoDB
    3. If missing or invalid, parse using parser function
    """
    #Check Redis
    data = load_from_redis(resume_id)
    if is_valid_parsed_data(data):
        print(f"[Cache] Loaded {resume_id} from Redis (valid)")
        return data
    elif data:
        print(f"[Cache] Loaded {resume_id} from Redis (INVALID)")

    
    data = load_from_mongo(resume_id)
    if is_valid_parsed_data(data):
        print(f"[Cache] Loaded {resume_id} from MongoDB (valid)")
        save_to_redis(resume_id, data)  # populate Redis
        return data
    elif data:
        print(f"[Cache] Loaded {resume_id} from MongoDB (INVALID)")

    print(f"[Parser] Parsing {resume_id}...")
    data = parse_function(resume_id)

    # Save to both caches
    save_to_mongo(resume_id, data)
    save_to_redis(resume_id, data)

    return data
