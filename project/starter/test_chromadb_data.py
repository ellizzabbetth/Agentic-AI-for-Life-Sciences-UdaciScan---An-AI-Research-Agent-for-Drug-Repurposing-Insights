from config import load_settings
import sys
import pysqlite3
sys.modules['sqlite3'] = pysqlite3
from chromadb import PersistentClient

import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
openai_client = OpenAI()
EMBED_MODEL = os.getenv("EMBED_MODEL", "text-embedding-3-small")  # OpenAI

def embed(texts):
    out = []
    B = 128
    for i in range(0, len(texts), B):
        chunk = texts[i:i + B]
        resp = openai_client.embeddings.create(model=EMBED_MODEL, input=chunk)
        out.extend([d.embedding for d in resp.data])
    return out


if __name__ == "__main__":
    settings = load_settings()

    cdbclient = PersistentClient(path=settings.chroma_path)
    col = cdbclient.get_or_create_collection(settings.collection)
    print("count:", col.count())

    query = "Parkinson's disease"
    q_emb = embed([query])
    res = col.query(
        query_embeddings=q_emb,
        n_results=5,
        include=["documents", "metadatas", "distances"],
    )
    for doc, meta, dist, _id in zip(
            res["documents"][0], res["metadatas"][0], res["distances"][0], res["ids"][0]
    ):
        pmid = meta.get("pmid")
        year = meta.get("year")
        print(_id, pmid, year, dist)

    print("done")