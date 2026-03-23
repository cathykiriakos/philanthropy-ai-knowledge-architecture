"""
Knowledge Graph — Phase 3: Structured ↔ Unstructured Integration
=================================================================
Builds and traverses the business-domain knowledge graph that links
structured grant data (Gold layer) with unstructured document chunks
(vector store) via concept nodes.

Implements multi-hop graph traversal (adapted from NiData's graph_query_layer.py)
for the philanthropic knowledge platform use case.

Node types:  Grant, Organization, ProgramArea, Disbursement,
             ReportChunk, TranscriptChunk, ResearchChunk, Concept

Edge types:  AWARDED_TO, FALLS_UNDER, IS_STATUS_UPDATE_FOR,
             REFERENCES_GRANT, DISCUSSES_CONCEPT, RELATED_CONCEPT,
             MENTIONED_IN, FUNDED_BY

Usage:
    from src.graph.knowledge_graph import KnowledgeGraph
    graph = KnowledgeGraph(config_path="config/config.yaml")
    result = graph.traverse_from_query("affordable housing Chicago", max_hops=3)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Enums and data models
# ---------------------------------------------------------------------------


class NodeType(str, Enum):
    GRANT = "Grant"
    ORGANIZATION = "Organization"
    PROGRAM_AREA = "ProgramArea"
    DISBURSEMENT = "Disbursement"
    REPORT_CHUNK = "ReportChunk"
    TRANSCRIPT_CHUNK = "TranscriptChunk"
    RESEARCH_CHUNK = "ResearchChunk"
    CONCEPT = "Concept"


class EdgeType(str, Enum):
    AWARDED_TO = "AWARDED_TO"
    FALLS_UNDER = "FALLS_UNDER"
    IS_STATUS_UPDATE_FOR = "IS_STATUS_UPDATE_FOR"
    REFERENCES_GRANT = "REFERENCES_GRANT"
    DISCUSSES_CONCEPT = "DISCUSSES_CONCEPT"
    RELATED_CONCEPT = "RELATED_CONCEPT"
    MENTIONED_IN = "MENTIONED_IN"
    FUNDED_BY = "FUNDED_BY"


@dataclass
class GraphNode:
    node_id: str
    node_type: NodeType
    label: str
    properties: dict[str, Any] = field(default_factory=dict)


@dataclass
class GraphEdge:
    edge_id: str
    source_node_id: str
    target_node_id: str
    edge_type: EdgeType
    weight: float = 1.0
    properties: dict[str, Any] = field(default_factory=dict)


@dataclass
class TraversalResult:
    """Result of a multi-hop graph traversal from a set of seed nodes."""

    seed_chunk_ids: list[str]
    grant_nodes: list[GraphNode]
    organization_nodes: list[GraphNode]
    concept_nodes: list[GraphNode]
    document_chunk_nodes: list[GraphNode]
    traversal_paths: list[list[str]]  # Each path is a list of node_ids
    hops_executed: int
    context_summary: str = ""


# ---------------------------------------------------------------------------
# Graph store backends
# ---------------------------------------------------------------------------


class BaseGraphStore:
    """
    Abstract graph store. The graph is stored as two tables:
      - graph_nodes (node_id, node_type, label, properties JSONB)
      - graph_edges (edge_id, source_node_id, target_node_id, edge_type, weight, properties JSONB)

    Backed by PostgreSQL (Docker) or Delta tables (Databricks).
    Multi-hop traversal uses recursive CTEs — no dedicated graph DB required.
    """

    def upsert_node(self, node: GraphNode) -> None:
        raise NotImplementedError

    def upsert_edge(self, edge: GraphEdge) -> None:
        raise NotImplementedError

    def get_neighbors(
        self,
        node_id: str,
        edge_types: list[EdgeType] | None = None,
        direction: str = "outbound",  # "outbound" | "inbound" | "both"
    ) -> list[tuple[GraphEdge, GraphNode]]:
        raise NotImplementedError

    def multi_hop_traverse(
        self,
        seed_node_ids: list[str],
        max_hops: int = 3,
        target_node_types: list[NodeType] | None = None,
    ) -> list[GraphNode]:
        raise NotImplementedError

    def get_node(self, node_id: str) -> GraphNode | None:
        raise NotImplementedError


class PostgreSQLGraphStore(BaseGraphStore):
    """
    PostgreSQL-backed graph store using recursive CTEs for multi-hop traversal.
    Used in Docker / local deployments.
    """

    def __init__(self, connection_string: str) -> None:
        self.connection_string = connection_string

    def _get_connection(self):
        import psycopg2
        import psycopg2.extras
        return psycopg2.connect(self.connection_string)

    def upsert_node(self, node: GraphNode) -> None:
        import json
        sql = """
            INSERT INTO graph.graph_nodes (node_id, node_type, label, properties)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (node_id) DO UPDATE
              SET label = EXCLUDED.label,
                  properties = EXCLUDED.properties,
                  updated_at = NOW()
        """
        with self._get_connection() as conn, conn.cursor() as cur:
            cur.execute(sql, (node.node_id, node.node_type.value, node.label, json.dumps(node.properties)))

    def upsert_edge(self, edge: GraphEdge) -> None:
        import json
        sql = """
            INSERT INTO graph.graph_edges
              (edge_id, source_node_id, target_node_id, edge_type, weight, properties)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (edge_id) DO UPDATE
              SET weight = EXCLUDED.weight,
                  properties = EXCLUDED.properties
        """
        with self._get_connection() as conn, conn.cursor() as cur:
            cur.execute(sql, (
                edge.edge_id, edge.source_node_id, edge.target_node_id,
                edge.edge_type.value, edge.weight, json.dumps(edge.properties)
            ))

    def multi_hop_traverse(
        self,
        seed_node_ids: list[str],
        max_hops: int = 3,
        target_node_types: list[NodeType] | None = None,
    ) -> list[GraphNode]:
        """
        Multi-hop traversal via recursive CTE.
        Returns all nodes reachable from seeds within max_hops.
        """
        import json
        target_types = (
            [t.value for t in target_node_types] if target_node_types else None
        )
        seed_list = ",".join(f"'{nid}'" for nid in seed_node_ids)

        sql = f"""
            WITH RECURSIVE traversal AS (
                -- Base case: seed nodes
                SELECT node_id, node_type, label, properties, 0 AS hop_depth,
                       ARRAY[node_id] AS path
                FROM graph.graph_nodes
                WHERE node_id IN ({seed_list})

                UNION ALL

                -- Recursive case: follow edges
                SELECT n.node_id, n.node_type, n.label, n.properties,
                       t.hop_depth + 1,
                       t.path || n.node_id
                FROM traversal t
                JOIN graph.graph_edges e
                  ON (e.source_node_id = t.node_id OR e.target_node_id = t.node_id)
                JOIN graph.graph_nodes n
                  ON n.node_id = CASE
                    WHEN e.source_node_id = t.node_id THEN e.target_node_id
                    ELSE e.source_node_id
                  END
                WHERE t.hop_depth < {max_hops}
                  AND NOT (n.node_id = ANY(t.path))  -- prevent cycles
            )
            SELECT DISTINCT ON (node_id) node_id, node_type, label, properties
            FROM traversal
            {"WHERE node_type = ANY(ARRAY[" + ",".join(f"'{t}'" for t in target_types) + "])" if target_types else ""}
            ORDER BY node_id
        """

        nodes = []
        try:
            with self._get_connection() as conn, conn.cursor() as cur:
                cur.execute(sql)
                for row in cur.fetchall():
                    nodes.append(GraphNode(
                        node_id=row[0],
                        node_type=NodeType(row[1]),
                        label=row[2],
                        properties=row[3] if isinstance(row[3], dict) else json.loads(row[3] or "{}"),
                    ))
        except Exception as exc:
            logger.exception("Multi-hop traversal failed: %s", exc)

        return nodes


# ---------------------------------------------------------------------------
# Knowledge Graph facade
# ---------------------------------------------------------------------------


class KnowledgeGraph:
    """
    High-level interface for the philanthropy knowledge graph.

    Provides:
    - Graph construction from structured (Gold layer) and unstructured (chunks) data
    - Multi-hop traversal from vector search results to structured grant context
    - Context assembly for RAG pipeline enrichment
    """

    def __init__(self, config_path: str = "config/config.yaml") -> None:
        import yaml
        with open(config_path) as f:
            self.config = yaml.safe_load(f)
        self.store = self._init_store()

    def _init_store(self) -> BaseGraphStore:
        platform = self.config.get("platform", {}).get("type", "standalone")
        if platform == "databricks":
            # In production: DatabricksGraphStore backed by Delta tables
            # return DatabricksGraphStore(self.config)
            logger.warning("Databricks graph store not yet implemented — falling back to no-op")
            return BaseGraphStore()  # type: ignore
        else:
            conn_str = self.config.get("database", {}).get("connection_string", "")
            return PostgreSQLGraphStore(conn_str)

    # ------------------------------------------------------------------
    # Graph construction
    # ------------------------------------------------------------------

    def add_grant(self, grant_id: str, amount: float, program_area: str,
                  org_name: str, award_date: str) -> None:
        """Add a grant node and its relationships to the graph."""
        import hashlib

        grant_node = GraphNode(
            node_id=f"grant_{grant_id}",
            node_type=NodeType.GRANT,
            label=grant_id,
            properties={"amount": amount, "award_date": award_date},
        )
        org_node = GraphNode(
            node_id=f"org_{hashlib.sha256(org_name.encode()).hexdigest()[:12]}",
            node_type=NodeType.ORGANIZATION,
            label=org_name,
            properties={},
        )
        pa_node = GraphNode(
            node_id=f"pa_{program_area.lower().replace(' ', '_')}",
            node_type=NodeType.PROGRAM_AREA,
            label=program_area,
            properties={},
        )

        self.store.upsert_node(grant_node)
        self.store.upsert_node(org_node)
        self.store.upsert_node(pa_node)

        self.store.upsert_edge(GraphEdge(
            edge_id=f"edge_{grant_node.node_id}_awarded_to_{org_node.node_id}",
            source_node_id=grant_node.node_id,
            target_node_id=org_node.node_id,
            edge_type=EdgeType.AWARDED_TO,
        ))
        self.store.upsert_edge(GraphEdge(
            edge_id=f"edge_{grant_node.node_id}_falls_under_{pa_node.node_id}",
            source_node_id=grant_node.node_id,
            target_node_id=pa_node.node_id,
            edge_type=EdgeType.FALLS_UNDER,
        ))

    def link_chunk_to_grant(self, chunk_id: str, grant_id: str,
                            confidence: float = 1.0) -> None:
        """Link a document chunk to a grant node."""
        self.store.upsert_edge(GraphEdge(
            edge_id=f"edge_{chunk_id}_status_for_{grant_id}",
            source_node_id=f"chunk_{chunk_id}",
            target_node_id=f"grant_{grant_id}",
            edge_type=EdgeType.IS_STATUS_UPDATE_FOR,
            weight=confidence,
        ))

    def add_concept(self, concept: str, chunk_id: str,
                    confidence: float = 0.8) -> None:
        """Add a concept node extracted from a chunk and link it."""
        concept_node = GraphNode(
            node_id=f"concept_{concept.lower().replace(' ', '_')}",
            node_type=NodeType.CONCEPT,
            label=concept,
            properties={},
        )
        self.store.upsert_node(concept_node)
        self.store.upsert_edge(GraphEdge(
            edge_id=f"edge_{chunk_id}_discusses_{concept_node.node_id}",
            source_node_id=f"chunk_{chunk_id}",
            target_node_id=concept_node.node_id,
            edge_type=EdgeType.DISCUSSES_CONCEPT,
            weight=confidence,
        ))

    # ------------------------------------------------------------------
    # Traversal
    # ------------------------------------------------------------------

    def traverse_from_chunks(
        self,
        chunk_ids: list[str],
        max_hops: int = 3,
    ) -> TraversalResult:
        """
        Starting from a set of vector-search-retrieved chunk IDs, traverse the
        graph to find related grants, organizations, and concepts.

        This is the core integration between Phase 2 (vector retrieval) and
        Phase 3 (structured context enrichment).

        Args:
            chunk_ids:  Chunk IDs returned by vector similarity search
            max_hops:   Maximum graph traversal depth (default 3)

        Returns:
            TraversalResult with structured context for RAG prompt assembly
        """
        seed_ids = [f"chunk_{cid}" for cid in chunk_ids]

        all_nodes = self.store.multi_hop_traverse(
            seed_node_ids=seed_ids,
            max_hops=max_hops,
        )

        grant_nodes = [n for n in all_nodes if n.node_type == NodeType.GRANT]
        org_nodes = [n for n in all_nodes if n.node_type == NodeType.ORGANIZATION]
        concept_nodes = [n for n in all_nodes if n.node_type == NodeType.CONCEPT]
        chunk_nodes = [n for n in all_nodes if n.node_type in (
            NodeType.REPORT_CHUNK, NodeType.TRANSCRIPT_CHUNK, NodeType.RESEARCH_CHUNK
        )]

        context_lines = []
        for g in grant_nodes:
            context_lines.append(
                f"Grant {g.label}: ${g.properties.get('amount', 'N/A')} "
                f"(awarded {g.properties.get('award_date', 'N/A')})"
            )
        for o in org_nodes:
            context_lines.append(f"Organization: {o.label}")
        for c in concept_nodes:
            context_lines.append(f"Related concept: {c.label}")

        return TraversalResult(
            seed_chunk_ids=chunk_ids,
            grant_nodes=grant_nodes,
            organization_nodes=org_nodes,
            concept_nodes=concept_nodes,
            document_chunk_nodes=chunk_nodes,
            traversal_paths=[],  # Populate if full path tracking is needed
            hops_executed=max_hops,
            context_summary="\n".join(context_lines),
        )
