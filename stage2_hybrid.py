import os
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["ANONYMIZED_TELEMETRY"] = "False"

from langchain_community.document_loaders import PyPDFLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_chroma import Chroma
from langchain_community.retrievers import BM25Retriever
from langchain.retrievers import EnsembleRetriever
from langchain_ollama import OllamaLLM
from langchain.chains import RetrievalQA
from langchain.prompts import PromptTemplate

# ---------- 1. 加载与切分 ----------
loader = PyPDFLoader("data.pdf")
docs = loader.load()
splitter = RecursiveCharacterTextSplitter(
    chunk_size=800, chunk_overlap=100,  # 增大块大小，保证句子完整
    separators=["\n\n", "\n", "。", "！", "？", " ", ""]
)
chunks = splitter.split_documents(docs)
print(f"切分后块数：{len(chunks)}")

# ---------- 2. 搭建双路检索器 ----------
embedding = HuggingFaceEmbeddings(
    model_name=r"C:\Users\tongzhihang\Desktop\agent1.0\bge-small-zh-v1.5", 
    model_kwargs={"device": "cpu"},
    encode_kwargs={"normalize_embeddings": True},
)

# 路线一：向量检索
vectorstore = Chroma.from_documents(
    documents=chunks, embedding=embedding,
    persist_directory="./chroma_stage2", collection_name="hybrid_rag",
)
vector_retriever = vectorstore.as_retriever(search_kwargs={"k": 2})

# 路线二：BM25 关键词检索
bm25_retriever = BM25Retriever.from_documents(chunks)
bm25_retriever.k = 2

# 混合检索：把两路融合在一起
hybrid_retriever = EnsembleRetriever(
    retrievers=[vector_retriever, bm25_retriever],
    weights=[0.5, 0.5], 
)

# ---------- 3. 构建 Prompt + LLM + 链 ----------
llm = OllamaLLM(model="qwen2.5:3b", temperature=0)

prompt = PromptTemplate.from_template(
    """请阅读以下参考资料，并回答问题。如果资料中没有包含答案，请直接回答“根据现有资料无法回答”，绝对不要猜测或重复问题。

【资料】：
{context}

【问题】：
{question}

【回答】："""
)

# 用 hybrid_retriever 构建问答链
qa_chain = RetrievalQA.from_chain_type(
    llm=llm,
    retriever=hybrid_retriever,
    chain_type="stuff",
    chain_type_kwargs={"prompt": prompt},
    return_source_documents=True,
)

# ---------- 4. 对比测试 ----------
# 这是一个包含精确型号的问题，向量检索容易翻车，BM25 能精准命中
test_question = "Redmi Note 7 是哪一年推出的？"

print("\n" + "=" * 50)
print(f"【提问】: {test_question}")

# 体验一下纯向量检索找出了什么
print("\n--- 纯向量检索找出的片段 ---")
for doc in vector_retriever.invoke(test_question):
    print(f"- {doc.page_content[:60]}...")

# 体验一下混合检索找出了什么
print("\n--- 混合检索找出的片段 ---")
for doc in hybrid_retriever.invoke(test_question):
    print(f"- {doc.page_content[:60]}...")

# 最终回答
print("\n--- 最终生成回答 ---")
result = qa_chain.invoke({"query": test_question})
print(result["result"])