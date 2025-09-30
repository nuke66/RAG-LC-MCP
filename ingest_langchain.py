import os
import argparse
from typing import List, Optional

from dotenv import load_dotenv
import chromadb
from chromadb.config import Settings

from langchain_community.document_loaders import DirectoryLoader, TextLoader, PyPDFLoader
from langchain_community.document_loaders.word_document import Docx2txtLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings


def load_documents(input_dir: str) -> List:
    loaders = [
        DirectoryLoader(input_dir, glob="**/*.txt", loader_cls=TextLoader, show_progress=True),
        DirectoryLoader(input_dir, glob="**/*.pdf", loader_cls=PyPDFLoader, show_progress=True),
        DirectoryLoader(input_dir, glob="**/*.docx", loader_cls=Docx2txtLoader, show_progress=True),
    ]
    docs: List = []
    for loader in loaders:
        docs.extend(loader.load())
    return docs


def chunk_documents(documents: List, chunk_size: int = 1200, chunk_overlap: int = 200) -> List:
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return splitter.split_documents(documents)


def main():
    load_dotenv()

    parser = argparse.ArgumentParser(description="Ingest documents to Chroma using LangChain")
    parser.add_argument("--input", required=True, help="Directory of source documents (txt, pdf, docx)")
    parser.add_argument("--collection", default=os.getenv("CHROMA_COLLECTION", "document_collection"))
    parser.add_argument("--host", default=os.getenv("CHROMA_HOST", "chroma"))
    parser.add_argument("--port", default=os.getenv("CHROMA_PORT", "8000"))
    parser.add_argument("--embedding_model", default=os.getenv("EMBEDDING_MODEL", "text-embedding-3-small"))
    args = parser.parse_args()

    # Load and chunk
    raw_docs = load_documents(args.input)
    if not raw_docs:
        print("No documents found")
        return
    chunks = chunk_documents(raw_docs)
    print(f"Loaded {len(raw_docs)} files; created {len(chunks)} chunks")

    # Embeddings
    openai_api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not openai_api_key:
        raise RuntimeError("OPENAI_API_KEY not set")
    openai_base_url = os.getenv("OPENAI_BASE_URL", "").strip() or None
    embeddings = OpenAIEmbeddings(model=args.embedding_model, api_key=openai_api_key, base_url=openai_base_url)

    # Chroma client
    client = chromadb.HttpClient(host=args.host, port=int(args.port), settings=Settings(allow_reset=False, anonymized_telemetry=False))
    collection = client.get_or_create_collection(args.collection)

    # Prepare payloads
    texts: List[str] = [c.page_content for c in chunks]
    metadatas = [c.metadata for c in chunks]
    ids = [f"doc_{i}" for i in range(len(chunks))]

    # Compute embeddings via LangChain wrapper (client-side)
    vectors = embeddings.embed_documents(texts)

    # Upsert into Chroma
    collection.upsert(documents=texts, embeddings=vectors, metadatas=metadatas, ids=ids)
    print(f"Upserted {len(texts)} chunks into collection '{args.collection}' at {args.host}:{args.port}")


if __name__ == "__main__":
    main()


