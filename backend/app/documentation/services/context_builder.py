from __future__ import annotations

from ai_services.graph.neo4j_client import get_neo4j_client
from ai_services.qdrant.revision_retrieval_service import search_revision


DOCUMENTATION_QUERIES = (
    "repository architecture entry points and major components",
    "modules packages services and their responsibilities",
    "HTTP API routes request handlers and public interfaces",
    "installation setup configuration dependencies and runtime commands",
)


# Prompt budget. On CPU the model reads ~12 tokens/s, so every token of
# context costs time; these limits keep the whole prompt (~3-4k tokens) inside
# the context window so nothing is silently truncated.
MAX_GRAPH_FILES = 80
MAX_SYMBOLS_PER_FILE = 8
MAX_CHUNKS = 8
MAX_CHUNK_CHARS = 1200


class DocumentationContextBuilder:
    """Builds bounded, source-attributed evidence for a documentation prompt."""

    def build(self, *, project_id: int, repository_id: int, analysis_id: int, commit_sha: str) -> str:
        graph_summary = self._graph_summary(project_id, analysis_id)
        chunks = self._retrieve_chunks(project_id, repository_id, commit_sha)
        return self._format_context(graph_summary, chunks)

    @staticmethod
    def _graph_summary(project_id: int, analysis_id: int) -> list[dict]:
        query = """
        MATCH (:Analysis {analysis_id: $analysis_id})-[:CONTAINS]->(file:File)
        WHERE file.project_id = $project_id
        OPTIONAL MATCH (file)-[:DEFINES_CLASS|DEFINES_FUNCTION]->(symbol)
        RETURN file.path AS path, file.language AS language,
               collect(DISTINCT symbol.name)[0..$max_symbols] AS symbols
        ORDER BY path
        LIMIT $max_files
        """
        with get_neo4j_client() as neo4j:
            return neo4j.execute(query, {
                "project_id": project_id,
                "analysis_id": analysis_id,
                "max_symbols": MAX_SYMBOLS_PER_FILE,
                "max_files": MAX_GRAPH_FILES,
            })

    @staticmethod
    def _retrieve_chunks(project_id: int, repository_id: int, commit_sha: str) -> list[dict]:
        deduplicated: dict[str, dict] = {}
        for query in DOCUMENTATION_QUERIES:
            for chunk in search_revision(
                project_id=project_id,
                repository_id=repository_id,
                commit_sha=commit_sha,
                query=query,
                limit=5,
            ):
                deduplicated.setdefault(str(chunk.get("chunk_id")), chunk)
        return list(deduplicated.values())[:MAX_CHUNKS]

    @staticmethod
    def _format_context(graph_summary: list[dict], chunks: list[dict]) -> str:
        graph_lines = [
            f"- {item.get('path')} ({item.get('language')}): {', '.join(item.get('symbols') or [])}"
            for item in graph_summary
        ]
        chunk_blocks = [
            "SOURCE: {path}:{start}-{end}\n---\n{content}\n---".format(
                path=chunk.get("file_path"),
                start=chunk.get("start_line"),
                end=chunk.get("end_line"),
                content=(chunk.get("content") or "")[:MAX_CHUNK_CHARS],
            )
            for chunk in chunks
        ]
        return "GRAPH SUMMARY\n" + "\n".join(graph_lines) + "\n\nRETRIEVED SOURCE\n" + "\n\n".join(chunk_blocks)
