import os
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["ANONYMIZED_TELEMETRY"] = "False"
os.environ["TAVILY_API_KEY"] = "tvly-3D6sWR-MyAf53KSq5WJN4wiu4N9DgcQYVvgqknKtZ18QdyOIb"  # <--- 换这里

from langchain_community.document_loaders import PyPDFLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_chroma import Chroma
from langchain_community.retrievers import BM25Retriever
from langchain.retrievers import EnsembleRetriever
from langchain_ollama import ChatOllama
from langchain_core.tools import tool
from langchain_community.tools.tavily_search import TavilySearchResults

from langgraph.prebuilt import create_react_agent




# ---------- 1. 重建混合检索并包装成工具 ----------
loader = PyPDFLoader("data.pdf")
docs = loader.load()
splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
chunks = splitter.split_documents(docs)

embedding = HuggingFaceEmbeddings(
    model_name=r"C:\Users\tongzhihang\Desktop\agent1.0\bge-small-zh-v1.5",
    model_kwargs={"device": "cpu"},
    encode_kwargs={"normalize_embeddings": True},
)

vectorstore = Chroma.from_documents(
    documents=chunks, embedding=embedding,
    persist_directory="./chroma_stage3", collection_name="agent_rag",
)
hybrid_retriever = EnsembleRetriever(
    retrievers=[
        vectorstore.as_retriever(search_kwargs={"k": 2}),
        BM25Retriever.from_documents(chunks, k=2),
    ],
    weights=[0.5, 0.5],
)

@tool
def search_knowledge_base(query: str) -> str:
    """当问题涉及公司内部文档、制度、手册、产品资料时，使用此工具检索本地知识库。"""
    docs = hybrid_retriever.invoke(query)
    if not docs:
        return "本地知识库中未找到相关内容。"
    return "\n\n---\n\n".join(d.page_content for d in docs)

# ---------- 2. 联网搜索工具 ----------
web_search_tool = TavilySearchResults(max_results=2)

# ---------- 3. 创建 Agent 及系统提示词 ----------
llm = ChatOllama(model="qwen2.5:3b", temperature=0)

system_prompt = """你是一个智能助理，你有两个工具：
1. search_knowledge_base：查本地内部文档（比如公司简介、产品历史等）。
2. tavily_search：查互联网上的实时或公开信息（比如新闻、天气、近期事件）。

【路由规则（必须遵守）】：
- 如果问题涉及小米公司的历史、数据（如成立时间、销量），优先使用 search_knowledge_base。
- 如果问题涉及实时信息、新闻、或者知识库中可能没有的内容，使用 tavily_search。
- 只能使用这两个工具，不要编造信息。"""

agent = create_react_agent(
    model=llm,
    tools=[search_knowledge_base, web_search_tool],
    state_modifier=system_prompt,  # 如果这里报错，请改成 prompt=system_prompt
)

# ---------- 4. 路由行为测试 ----------
test_cases = [
    "小米是哪一年成立的？",         # 测试点：应该走本地知识库
    "今天北京天气怎么样？",         # 测试点：应该走联网搜索
]

for q in test_cases:
    print("\n" + "=" * 50)
    print(f"用户：{q}")
    result = agent.invoke({"messages": [("user", q)]})
    
    # 打印 Agent 的思考过程（工具调用）
    for msg in result["messages"]:
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            print(f"  [Agent 决策] 调用了工具：{[tc['name'] for tc in msg.tool_calls]}")
            
    # 打印最终回答
    print(f"  [最终回答]：{result['messages'][-1].content[:150]}...")