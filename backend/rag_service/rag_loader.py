from langchain_community.vectorstores import FAISS
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.document_loaders import TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
import os
import glob

vectorstore = None

def create_vectorstore():
    """创建 FAISS 向量索引"""
    markdown_dir = "rag/markdown"
    if not os.path.exists(markdown_dir):
        print(f"⚠️ Markdown 目录不存在: {markdown_dir}")
        return None

    markdown_files = glob.glob(f"{markdown_dir}/*.md")
    if not markdown_files:
        print(f"⚠️ 未找到 Markdown 文件: {markdown_dir}")
        return None

    docs = []
    for file_path in markdown_files:
        loader = TextLoader(file_path, encoding="utf-8")
        docs.extend(loader.load())

    text_splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
    texts = text_splitter.split_documents(docs)

    embeddings = HuggingFaceEmbeddings(
        model_name="BAAI/bge-small-zh-v1.5",
        model_kwargs={'device': 'cpu'},
        encode_kwargs={'normalize_embeddings': True}
    )

    vectorstore = FAISS.from_documents(texts, embeddings)

    save_path = "rag/data/vectorstores/faiss_index"
    os.makedirs(save_path, exist_ok=True)
    vectorstore.save_local(save_path)
    print(f"✅ FAISS 向量索引已创建: {save_path}")
    return vectorstore

def load_vectorstore():
    global vectorstore
    if vectorstore is not None:
        return vectorstore

    faiss_url = "rag/data/vectorstores/faiss_index"

    if not os.path.exists(faiss_url):
        print(f"⚠️ FAISS 索引不存在，开始创建...")
        vectorstore = create_vectorstore()
        return vectorstore

    embeddings = HuggingFaceEmbeddings(
        model_name="BAAI/bge-small-zh-v1.5",
        model_kwargs={'device': 'cpu'},
        encode_kwargs={'normalize_embeddings': True}
    )
    vectorstore = FAISS.load_local(faiss_url, embeddings, allow_dangerous_deserialization=True)
    print("✅ FAISS 向量索引已加载")
    return vectorstore
