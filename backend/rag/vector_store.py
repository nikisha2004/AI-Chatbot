import chromadb
from sentence_transformers import SentenceTransformer
from langchain_text_splitters import RecursiveCharacterTextSplitter

# Persistent Chroma DB
client = chromadb.PersistentClient(path="./chroma_db")

collection = client.get_or_create_collection("documents")

model = SentenceTransformer("all-MiniLM-L6-v2")

splitter = RecursiveCharacterTextSplitter(
    chunk_size=600,
    chunk_overlap=100
)


def add_document(session_id: str, text: str):

    chunks = splitter.split_text(text)

    if not chunks:
        return

    embeddings = model.encode(chunks).tolist()

    ids = [f"{session_id}_{i}" for i in range(len(chunks))]

    collection.add(
        ids=ids,
        embeddings=embeddings,
        documents=chunks,
        metadatas=[{"session_id": session_id}] * len(chunks)
    )


def search_documents(session_id: str, query: str, k=3):

    embedding = model.encode(query).tolist()

    results = collection.query(
        query_embeddings=[embedding],
        n_results=k,
        where={"session_id": session_id}
    )

    return results.get("documents", [[]])[0]
