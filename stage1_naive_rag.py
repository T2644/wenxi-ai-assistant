import os

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["ANONYMIZED_TELEMETRY"] = "False"  

# ... 你的其他 import ...
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"   # 国内下载 embedding 模型用镜像
os.environ["SENTENCE_TRANSFORMERS_HOME"] = "./models" # 指定模型缓存路径
os.environ["MODELSCOPE_CACHE"] = "./models"           # 指定 ModelScope 缓存路径
# 核心：将下载源指向 ModelScope
os.environ["HF_ENDPOINT"] = "https://www.modelscope.cn" 

from langchain_community.document_loaders import PyPDFLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_chroma import Chroma
from langchain_ollama import OllamaLLM
from langchain.chains import RetrievalQA
from langchain.prompts import PromptTemplate

# ---------- 1. 加载与切分 ----------
loader = PyPDFLoader("data.pdf")
docs = loader.load()

splitter = RecursiveCharacterTextSplitter(
    chunk_size=500,
    chunk_overlap=50,
    separators=["\n\n", "\n", "。", "！", "？", " ", ""]
)
chunks = splitter.split_documents(docs)
print(f"原始文档页数：{len(docs)}，切分后块数：{len(chunks)}")



# ---------- 2. 向量化并存入 Chroma ----------
embedding = HuggingFaceEmbeddings(
    # 强制使用本地绝对路径，避免任何路径解析错误
    model_name=r"C:\Users\tongzhihang\Desktop\agent1.0\bge-small-zh-v1.5", 
    model_kwargs={"device": "cpu"},
    encode_kwargs={"normalize_embeddings": True},
)

vectorstore = Chroma.from_documents(
    documents=chunks,
    embedding=embedding,
    persist_directory="./chroma_stage1",
    collection_name="naive_rag",
)
retriever = vectorstore.as_retriever(search_kwargs={"k": 3})

# ---------- 3. 构建 Prompt + LLM + 链 ----------
llm = OllamaLLM(model="qwen2.5:3b", temperature=0)

prompt = PromptTemplate.from_template(
    """你是一个严谨的文档问答助手。请阅读以下资料，并回答问题。

【资料】：
{context}

【问题】：
{question}

【要求】：
1. 如果资料中有答案，请直接给出简洁的回答。
2. 如果资料中找不到答案，请直接回答“根据现有资料无法回答”，绝对不要编造。
3. 不要重复问题。

【回答】："""
)

qa_chain = RetrievalQA.from_chain_type(
    llm=llm,
    retriever=retriever,
    chain_type="stuff",
    chain_type_kwargs={"prompt": prompt},
    return_source_documents=True,
)

# ---------- 4. 提问 ----------
question = "小米科技有限责任公司是哪一年成立的？"
result = qa_chain.invoke({"query": question})

print("\n=== 回答 ===")
print(result["result"])
print("\n=== 来源片段（前2条）===")
for i, doc in enumerate(result["source_documents"][:2]):
    print(f"[{i+1}] {doc.page_content[:200]}...")