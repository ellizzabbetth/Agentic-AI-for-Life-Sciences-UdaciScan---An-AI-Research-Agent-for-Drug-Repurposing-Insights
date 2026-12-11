# Utility function to connect to and retrieve the ChromaDB vector store collection.

# Chroma needs sqlite3 >= 3.35; swap in the bundled modern build if available.
try:
    __import__("pysqlite3")
    import sys
    sys.modules["sqlite3"] = sys.modules.pop("pysqlite3")
except ImportError:
    pass

from chromadb import PersistentClient


def get_vs(path: str, collection: str):
    client = PersistentClient(path=path)
    return client.get_or_create_collection(collection)


if __name__ == "__main__":
    from config import load_settings
    settings = load_settings()
    print("count:", get_vs(settings.chroma_path, settings.collection).count())