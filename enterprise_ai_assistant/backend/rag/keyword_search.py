import re

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from ..models import User

# Common words that usually add little value
# to keyword searching.
STOP_WORDS = {
    "a", "an", "the",
    "is", "are", "was", "were",
    "do", "does", "did",
    "what", "how", "when", "where", "who", "why",
    "can", "could", "would", "should",
    "about", "please", "tell", "me",
    "and", "or", "of", "in", "on", "at",
    "to", "for", "from", "with", "by",
    "as", "be", "been", "being",
    "it", "they", "them", "this", "that",
    "these", "those",
    "i", "we", "you", "he", "she",
    "their", "his", "her", "my", "our", "your",
    "if", "then", "than", "all"
}

def extract_search_terms(query: str) -> list[str]:
    """
    Extract useful search terms from a question.
    Preserve important numbers and identifiers.
    """

    raw_terms = re.findall(
        r"[\w]+",
        query.lower(),
        flags=re.UNICODE
    )

    terms = []

    for term in raw_terms:

        if term in STOP_WORDS:
            continue

        # Retain numbers even if they are short.
        if len(term) < 2 and not term.isdigit():
            continue

        if term not in terms:
            terms.append(term)

    return terms

def build_fts_query(query: str) -> str:
    """
    Convert terms into a safe SQLite FTS5 query.

    Example:
    HR-2026-014 becomes:
    "hr" OR "2026" OR "014"
    """

    terms = extract_search_terms(query)

    # Quote each term so user input cannot introduce
    # FTS5 operators or query syntax.
    quoted_terms = [
        '"' + term.replace('"', '""') + '"'
        for term in terms
    ]

    return " OR ".join(quoted_terms)

def initialize_keyword_search(engine: Engine):
    """
    Create the FTS5 index and synchronization triggers.

    This implementation is for SQLite.
    """

    if engine.dialect.name != "sqlite":
        raise RuntimeError(
            "SQLite FTS5 is only supported with SQLite. "
            "Use a PostgreSQL search implementation "
            "when migrating the database."
        )

    try:

        with engine.begin() as connection:

            # Check whether the FTS table already exists.
            existing_table = connection.exec_driver_sql(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                AND name = 'document_chunks_fts'
                """
            ).first()

            is_new_table = existing_table is None

            # Create a full-text index linked to the
            # existing document_chunks table.
            connection.exec_driver_sql(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS
                document_chunks_fts
                USING fts5(
                    chunk_text,
                    content='document_chunks',
                    content_rowid='id',
                    tokenize='unicode61 remove_diacritics 2'
                )
                """
            )

            # Automatically index new chunks.
            connection.exec_driver_sql(
                """
                CREATE TRIGGER IF NOT EXISTS
                document_chunks_ai
                AFTER INSERT ON document_chunks
                BEGIN
                    INSERT INTO document_chunks_fts(
                        rowid,
                        chunk_text
                    )
                    VALUES (
                        new.id,
                        new.chunk_text
                    );
                END;
                """
            )

            # Automatically remove deleted chunks.
            connection.exec_driver_sql(
                """
                CREATE TRIGGER IF NOT EXISTS
                document_chunks_ad
                AFTER DELETE ON document_chunks
                BEGIN
                    INSERT INTO document_chunks_fts(
                        document_chunks_fts,
                        rowid,
                        chunk_text
                    )
                    VALUES (
                        'delete',
                        old.id,
                        old.chunk_text
                    );
                END;
                """
            )

            # Synchronize updates to existing chunks.
            connection.exec_driver_sql(
                """
                CREATE TRIGGER IF NOT EXISTS
                document_chunks_au
                AFTER UPDATE ON document_chunks
                BEGIN
                    INSERT INTO document_chunks_fts(
                        document_chunks_fts,
                        rowid,
                        chunk_text
                    )
                    VALUES (
                        'delete',
                        old.id,
                        old.chunk_text
                    );

                    INSERT INTO document_chunks_fts(
                        rowid,
                        chunk_text
                    )
                    VALUES (
                        new.id,
                        new.chunk_text
                    );
                END;
                """
            )

            # Populate the search index with existing
            # chunks the first time it is created.
            if is_new_table:

                connection.exec_driver_sql(
                    """
                    INSERT INTO document_chunks_fts(
                        document_chunks_fts
                    )
                    VALUES ('rebuild')
                    """
                )

    except Exception as exc:

        raise RuntimeError(
            "Could not initialize SQLite FTS5. "
            "Check whether your SQLite installation "
            "supports the FTS5 extension."
        ) from exc

def search_keyword_candidates(
    query: str,
    current_user: User,
    db: Session,
    limit: int = 25
):
    """
    Search document chunks using SQLite FTS5.

    Permissions are enforced directly in SQLite.
    """

    terms = extract_search_terms(query)
    match_query = build_fts_query(query)

    if not match_query:
        return []

    if current_user.role not in ("admin", "employee"):
        raise PermissionError(
            "Unsupported user role."
        )

    sql_query = """
        SELECT
            c.id AS chunk_id,
            c.chunk_text AS chunk_text,
            bm25(document_chunks_fts) AS keyword_score

        FROM document_chunks_fts

        JOIN document_chunks c
            ON c.id = document_chunks_fts.rowid

        JOIN documents d
            ON d.id = c.document_id

        WHERE document_chunks_fts MATCH :match_query

        AND d.status = 'ready'
        AND d.is_current = 1
        AND d.is_deleted = 0
    """

    parameters = {
        "match_query": match_query,
        "limit": max(1, min(limit, 100))
    }

    # Enforce document visibility before returning results.
    if current_user.role == "employee":

        department_allowed = "0"
        if current_user.department_id is not None:
            department_allowed = """
                EXISTS (
                    SELECT 1
                    FROM document_department_access dda
                    JOIN departments dep ON dep.id = dda.department_id
                    WHERE dda.document_id = d.id
                      AND dda.department_id = :department_id
                      AND dep.is_active = 1
                )
            """
            parameters["department_id"] = current_user.department_id

        role_allowed = "0"
        if current_user.custom_role_id is not None:
            role_allowed = """
                EXISTS (
                    SELECT 1
                    FROM document_role_access dra
                    WHERE dra.document_id = d.id
                      AND dra.role_id = :role_id
                )
            """
            parameters["role_id"] = current_user.custom_role_id

        sql_query += f"""
            AND (
                d.visibility = 'all_employees'
                OR (
                    d.visibility = 'selected_departments'
                    AND ({department_allowed})
                )
                OR (
                    d.visibility = 'selected_roles'
                    AND ({role_allowed})
                )
                OR (
                    d.visibility = 'departments_and_roles'
                    AND ({department_allowed})
                    AND ({role_allowed})
                )
            )
        """
            
    sql_query += """
        ORDER BY keyword_score ASC
        LIMIT :limit
    """

    rows = db.execute(
        text(sql_query),
        parameters
    ).mappings().all()

    results = []

    for rank, row in enumerate(rows, start=1):

        content_terms = set(
            re.findall(
                r"[\w]+",
                row["chunk_text"].lower(),
                flags=re.UNICODE
            )
        )

        matched_terms = len(
            set(terms).intersection(content_terms)
        )

        results.append({

            "chunk_id": row["chunk_id"],

            "keyword_rank": rank,

            "keyword_score": float(
                row["keyword_score"]
            ),

            "keyword_terms_matched": matched_terms,

            "keyword_query_terms": len(terms)

        })

    return results