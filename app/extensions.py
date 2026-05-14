from pymongo import MongoClient

mongo_client = None
mongo_collection = None


def init_mongo(app):
    global mongo_client, mongo_collection
    mongo_client = MongoClient(app.config["MONGODB_URI"])
    db = mongo_client[app.config["MONGO_DB_NAME"]]
    mongo_collection = db[app.config["MONGO_COLLECTION_NAME"]]