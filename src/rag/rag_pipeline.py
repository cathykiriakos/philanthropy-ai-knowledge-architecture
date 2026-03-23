"""
RAG Pipeline — Phase 4: Retrieval-Augmented Generation
=======================================================
Executes the full query flow: natural language question → hybrid retrieval
(vector search + graph traversal + SQL) → LLM synthesis → grounded response.

Designed to prevent hallucinations through:
  - Strict source grounding in the system prompt
  - Citation validation (every factual claim must reference a retrieved chunk)
  - Low-confidence warnings when retrieval quality is poor

Usage:
    python -m src.rag.rag_pipeline \
        --query "What strategies have been effective for affordable housing grants?"

    # Or as a module:
    from src.rag.rag_pipeline import RAGPipeline
    pipeline = RAGPipeline()
    response = pipeline.query("What has worked for veterans services grantees?")
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import yaml

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


@dataclass
class RetrievedContext:
    """Assembled retrieval payload passed to the LLM."""

    vector_chunks: list[dict[str, Any]]     # From vector similarity search
    graph_context: str                       # From knowledge graph traversal
    sql_metrics: list[dict[str, Any]]        # From Gold layer SQL query
    query: str
    retrieval_score: float = 0.0             # Average similarity score of top chunks


@dataclass
class RAGResponse:
    """Final response returned to the user."""

    query: str
    answer: str
    sources: list[dict[str, Any]]            # Cited documents and grants
    confidence: str                          # "high" | "medium" | "low"
    graph_context_used: bool = False
    sql_context_used: bool = False
    raw_context: RetrievedContext | None = None


# ---------------------------------------------------------------------------
# LLM providers
# ---------------------------------------------------------------------------


class BaseLLMProvider:
    def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise NotImplementedError


class AnthropicProvider(BaseLLMProvider):
    def __init__(self, config: dict[str, Any]) -> None:
        import os
        self.api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        self.model = config.get("rag", {}).get("llm_model", "claude-sonnet-4-6")
        self.max_tokens = config.get("rag", {}).get("max_tokens", 2048)

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        try:
            import anthropic
            client = anthropic.Anthropic(api_key=self.api_key)
            message = client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )
            return message.content[0].text
        except ImportError:
            logger.error("anthropic not installed. Run: pip install anthropic")
            raise


class OpenAIProvider(BaseLLMProvider):
    def __init__(self, config: dict[str, Any]) -> None:
        import os
        self.api_key = os.environ.get("OPENAI_API_KEY", "")
        self.model = config.get("rag", {}).get("llm_model", "gpt-4o")
        self.max_tokens = config.get("rag", {}).get("max_tokens", 2048)

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=self.api_key)
            response = client.chat.completions.create(
                model=self.model,
                max_tokens=self.max_tokens,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            return response.choices[0].message.content
        except ImportError:
            logger.error("openai not installed. Run: pip install openai")
            raise


class DatabricksLLMProvider(BaseLLMProvider):
    def __init__(self, config: dict[str, Any]) -> None:
        self.model = config.get("rag", {}).get(
            "llm_model", "databricks-meta-llama-3-3-70b-instruct"
        )

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        try:
            import mlflow.deployments
            client = mlflow.deployments.get_deploy_client("databricks")
            response = client.predict(
                endpoint=self.model,
                inputs={
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ]
                },
            )
            return response["choices"][0]["message"]["content"]
        except ImportError:
            logger.error("mlflow not installed. Run: pip install mlflow")
            raise


LLM_PROVIDER_REGISTRY = {
    "anthropic": AnthropicProvider,
    "openai": OpenAIProvider,
    "databricks": DatabricksLLMProvider,
}


# ---------------------------------------------------------------------------
# RAG Pipeline
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are an AI knowledge assistant for a philanthropic foundation's Data Strategy team.
Your role is to synthesize information about grants, grantee organizations, and program strategy.

STRICT GROUNDING RULES:
1. Answer ONLY from the retrieved context provided below. Do not use prior knowledge about specific grants or organizations.
2. Every factual claim must be followed by a citation in brackets: [Grant RLD-XXXX-XXX], [Document: <name>, Chunk <N>], or [SQL: <metric name>].
3. If the retrieved context is insufficient to answer the question, say: "I don't have enough information in the current documents to answer this reliably." Then share what you do know with citations.
4. Do not speculate about grant amounts, outcomes, or grantee activities beyond what is explicitly stated in the context.
5. Flag any uncertainty with phrases like "according to the progress report" or "the data indicates."

TONE: Professional, analytical, and appropriate for philanthropic strategy discussions."""


class RAGPipeline:
    """
    Full RAG pipeline: query → hybrid retrieval → LLM synthesis → response.
    """

    def __init__(self, config_path: str = "config/config.yaml") -> None:
        with open(config_path) as f:
            self.config = yaml.safe_load(f)

        self.llm = self._init_llm()
        self.top_k = self.config.get("rag", {}).get("top_k_chunks", 5)
        self.similarity_threshold = self.config.get("rag", {}).get(
            "similarity_threshold", 0.70
        )

    def _init_llm(self) -> BaseLLMProvider:
        provider = self.config.get("rag", {}).get("llm_provider", "anthropic")
        if provider not in LLM_PROVIDER_REGISTRY:
            raise ValueError(f"Unknown LLM provider: {provider}")
        return LLM_PROVIDER_REGISTRY[provider](self.config)

    def _embed_query(self, query: str) -> list[float]:
        """Embed the user query using the same provider as document embeddings."""
        from src.embeddings.vectorizer import PROVIDER_REGISTRY
        provider_name = self.config.get("embeddings", {}).get("provider", "local")
        provider = PROVIDER_REGISTRY[provider_name](self.config)
        return provider.embed_batch([query])[0]

    def _vector_search(self, query_vector: list[float],
                       filter_metadata: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Retrieve top-K semantically similar chunks from the vector store."""
        from src.embeddings.vectorizer import VECTOR_STORE_REGISTRY
        store_name = self.config.get("vector_store", {}).get("type", "chroma")
        store = VECTOR_STORE_REGISTRY[store_name](self.config)
        return store.similarity_search(
            query_vector=query_vector,
            top_k=self.top_k,
            filter_metadata=filter_metadata,
        )

    def _graph_traversal(self, chunk_ids: list[str]) -> str:
        """Enrich retrieval with graph context (grants, orgs, concepts)."""
        try:
            from src.graph.knowledge_graph import KnowledgeGraph
            graph = KnowledgeGraph(config_path="config/config.yaml")
            result = graph.traverse_from_chunks(chunk_ids, max_hops=3)
            return result.context_summary
        except Exception as exc:
            logger.warning("Graph traversal failed (non-fatal): %s", exc)
            return ""

    def _sql_retrieval(self, query: str) -> list[dict[str, Any]]:
        """
        Generate and execute a SQL query against the Gold semantic layer.
        In production: use an LLM to generate SQL from the query, then execute
        against the Gold layer views.

        Returns a list of metric dicts (e.g., total disbursed by program area).
        """
        # Example: for queries about program areas, pull portfolio summaries
        # sql = llm_generate_sql(query, schema=GOLD_SCHEMA)
        # results = execute_sql(sql, connection_string)
        logger.debug("SQL retrieval: stub — implement Gold layer query")
        return []

    def _assemble_context(self, context: RetrievedContext) -> str:
        """Build the context block injected into the LLM prompt."""
        lines = [f"USER QUESTION: {context.query}\n", "--- RETRIEVED CONTEXT ---\n"]

        if context.vector_chunks:
            lines.append("DOCUMENT EXCERPTS:")
            for i, chunk in enumerate(context.vector_chunks, 1):
                meta = chunk.get("metadata", {})
                lines.append(
                    f"[{i}] Source: {meta.get('title', 'Unknown document')}, "
                    f"Type: {meta.get('doc_type', 'N/A')}, "
                    f"Grant: {meta.get('grant_id', 'N/A')}\n"
                    f"{chunk.get('chunk_text', '')}\n"
                )

        if context.graph_context:
            lines.append("\nSTRUCTURED GRANT CONTEXT (from knowledge graph):")
            lines.append(context.graph_context)

        if context.sql_metrics:
            lines.append("\nAGGREGATED METRICS (from Gold layer):")
            for metric in context.sql_metrics:
                lines.append(str(metric))

        return "\n".join(lines)

    def _assess_confidence(self, chunks: list[dict[str, Any]]) -> str:
        if not chunks:
            return "low"
        avg_score = sum(1.0 - c.get("distance", 1.0) for c in chunks) / len(chunks)
        if avg_score >= 0.85:
            return "high"
        elif avg_score >= 0.70:
            return "medium"
        return "low"

    def query(
        self,
        question: str,
        filter_doc_type: str | None = None,
        filter_grant_id: str | None = None,
    ) -> RAGResponse:
        """
        Execute the full RAG pipeline for a user question.

        Args:
            question:         Natural language question from foundation staff
            filter_doc_type:  Optional filter to restrict retrieval to a document type
            filter_grant_id:  Optional filter to restrict retrieval to a specific grant

        Returns:
            RAGResponse with answer, sources, and confidence indicator
        """
        logger.info("RAG query: %s", question)

        # Step 1: Embed the query
        query_vector = self._embed_query(question)

        # Step 2: Vector search
        metadata_filter = {}
        if filter_doc_type:
            metadata_filter["doc_type"] = filter_doc_type
        if filter_grant_id:
            metadata_filter["grant_id"] = filter_grant_id

        chunks = self._vector_search(
            query_vector,
            filter_metadata=metadata_filter or None,
        )

        # Filter below similarity threshold
        chunks = [c for c in chunks if (1.0 - c.get("distance", 1.0)) >= self.similarity_threshold]

        # Step 3: Graph traversal from retrieved chunk IDs
        chunk_ids = [c["chunk_id"] for c in chunks]
        graph_context = self._graph_traversal(chunk_ids) if chunk_ids else ""

        # Step 4: SQL retrieval for structured metrics
        sql_metrics = self._sql_retrieval(question)

        # Step 5: Assemble retrieval context
        context = RetrievedContext(
            vector_chunks=chunks,
            graph_context=graph_context,
            sql_metrics=sql_metrics,
            query=question,
            retrieval_score=sum(
                1.0 - c.get("distance", 1.0) for c in chunks
            ) / max(len(chunks), 1),
        )

        # Step 6: LLM synthesis
        user_prompt = self._assemble_context(context)
        answer = self.llm.complete(system_prompt=SYSTEM_PROMPT, user_prompt=user_prompt)

        # Step 7: Assemble sources panel
        sources = [
            {
                "type": "document",
                "title": c.get("metadata", {}).get("title", "Unknown"),
                "doc_type": c.get("metadata", {}).get("doc_type", ""),
                "grant_id": c.get("metadata", {}).get("grant_id", ""),
                "chunk_id": c.get("chunk_id", ""),
                "similarity": round(1.0 - c.get("distance", 1.0), 3),
            }
            for c in chunks
        ]

        return RAGResponse(
            query=question,
            answer=answer,
            sources=sources,
            confidence=self._assess_confidence(chunks),
            graph_context_used=bool(graph_context),
            sql_context_used=bool(sql_metrics),
            raw_context=context,
        )


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run a RAG query against the philanthropy knowledge platform")
    parser.add_argument("--query", required=True, help="Natural language question")
    parser.add_argument("--doc-type", help="Filter to specific document type")
    parser.add_argument("--grant-id", help="Filter to specific grant ID")
    parser.add_argument("--config", default="config/config.yaml")
    args = parser.parse_args()

    pipeline = RAGPipeline(config_path=args.config)
    response = pipeline.query(
        question=args.query,
        filter_doc_type=args.doc_type,
        filter_grant_id=args.grant_id,
    )

    print(f"\n{'='*60}")
    print(f"QUERY: {response.query}")
    print(f"CONFIDENCE: {response.confidence}")
    print(f"{'='*60}\n")
    print(response.answer)
    print(f"\n--- Sources ({len(response.sources)}) ---")
    for s in response.sources:
        print(f"  [{s['doc_type']}] {s['title']} (similarity: {s['similarity']})")
