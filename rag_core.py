"""兼容旧版 RAGSystem 接口的问答内核。

新版应用使用纯 Python 的混合检索（BM25 + 字符 n-gram TF-IDF），并通过
Ollama 调用本地模型，不再需要 Chroma、PyTorch、LangChain 等重型依赖。
旧的 LangChain 版实现保存在 legacy/rag_core_langchain.py，方便对照学习。

如果旧代码只需要 `RAGSystem(...).chat(question)`，可以直接继续使用本文件。
"""
from __future__ import annotations

from pathlib import Path

from wenxi.engine import DocumentAssistantEngine, ImportRequest
from wenxi.paths import app_data_dir


class RAGSystem:
    def __init__(
        self,
        pdf_path: str = "./data/data.pdf",
        rebuild_db: bool = False,
        data_dir=None,
    ):
        # rebuild_db 仅为兼容旧签名保留；新版不会清空用户已导入的资料。
        # 如需重建索引，直接再次导入或在界面中移除后重新导入即可。
        self.rebuild_db = rebuild_db
        self.engine = DocumentAssistantEngine(
            data_dir=Path(data_dir) if data_dir else app_data_dir(),
            auto_seed=True,
        )
        candidate = Path(pdf_path).expanduser() if pdf_path else None
        if candidate is not None and candidate.exists():
            # 若与随应用附带的示例资料内容相同，知识库会自动跳过。
            self.engine.import_requests([ImportRequest("file", str(candidate))])

    @property
    def agent(self):
        return self.engine

    def chat(self, question: str) -> str:
        return self.engine.chat(question)
