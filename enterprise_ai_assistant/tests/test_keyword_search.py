from sqlalchemy import create_engine

from backend.rag.keyword_search import (
    extract_search_terms,
    build_fts_query,
    initialize_keyword_search
)

def test_extract_policy_number():

    terms = extract_search_terms(
        "What does policy HR-2026-014 say?"
    )

    assert "hr" in terms
    assert "2026" in terms
    assert "014" in terms

def test_build_fts_query():

    query = build_fts_query(
        "What does policy HR-2026-014 say?"
    )

    assert '"hr"' in query
    assert '"2026"' in query
    assert '"014"' in query
    assert " OR " in query

def test_fts_index_tracks_insert_update_and_delete():

    engine = create_engine("sqlite://")

    with engine.begin() as connection:

        connection.exec_driver_sql(
            """
            CREATE TABLE document_chunks (
                id INTEGER PRIMARY KEY,
                chunk_text TEXT NOT NULL
            )
            """
        )

    # Create the FTS table and synchronization triggers.
    initialize_keyword_search(engine)

    # Insert a chunk.
    with engine.begin() as connection:

        connection.exec_driver_sql(
            """
            INSERT INTO document_chunks(id, chunk_text)
            VALUES (1, 'Policy HR-2026-014 covers annual leave.')
            """
        )

        rows = connection.exec_driver_sql(
            """
            SELECT rowid
            FROM document_chunks_fts
            WHERE document_chunks_fts MATCH ?
            """,
            ('"hr" AND "2026" AND "014"',)
        ).all()

        assert len(rows) == 1

    # Update the chunk.
    with engine.begin() as connection:

        connection.exec_driver_sql(
            """
            UPDATE document_chunks
            SET chunk_text = 'The policy covers employee benefits.'
            WHERE id = 1
            """
        )

        rows = connection.exec_driver_sql(
            """
            SELECT rowid
            FROM document_chunks_fts
            WHERE document_chunks_fts MATCH ?
            """,
            ('"benefits"',)
        ).all()

        assert len(rows) == 1

    # Delete the chunk.
    with engine.begin() as connection:

        connection.exec_driver_sql(
            """
            DELETE FROM document_chunks
            WHERE id = 1
            """
        )

        rows = connection.exec_driver_sql(
            """
            SELECT rowid
            FROM document_chunks_fts
            WHERE document_chunks_fts MATCH ?
            """,
            ('"benefits"',)
        ).all()

        assert len(rows) == 0

    engine.dispose()