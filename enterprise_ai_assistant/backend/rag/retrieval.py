from ..models import Document, DocumentChunk, User

from .embeddings import embed_query

from .vector_store import get_collection
from .permissions import apply_document_access_filter
from .keyword_search import search_keyword_candidates

RRF_CONSTANT = 60

def search_company_knowledge(
    query: str,
    current_user: User,
    db,
    top_k: int = 5,
    search_mode: str = "hybrid"
):
    """
    Hybrid search using:
    1. ChromaDB semantic search.
    2. SQLite FTS5 keyword search.
    3. Reciprocal Rank Fusion.

    SQLite remains the authority for permissions.
    """
    if search_mode not in ("semantic", "keyword", "hybrid"):
        raise ValueError(
            "Search mode must be semantic, keyword or hybrid."
        )

    if not query or not query.strip():
        raise ValueError(
            "Search query cannot be empty."
        )

    if top_k < 1 or top_k > 50:
        raise ValueError(
            "top_k must be between 1 and 50."
        )

    if current_user.role not in ("admin", "employee"):
        raise PermissionError(
            "Unsupported user role."
        )

    # ------------------------------------------------
    # PART 1: SEMANTIC SEARCH
    # ------------------------------------------------

    collection = get_collection()

    semantic_candidates = []

    if search_mode in ("semantic", "hybrid"):

        collection = get_collection()


    total_vectors = collection.count()

    if total_vectors > 0:

        # Retrieve extra candidates to allow
        # permission filtering and result fusion.
        search_limit = min(
            total_vectors,
            max(20, top_k * 5)
        )

        query_embedding = embed_query(query)

        # Use ChromaDB metadata as an initial filter.
        # SQLite will independently verify permissions.
        metadata_filter = None

        
        search_results = collection.query(
            query_embeddings=[query_embedding],

            n_results=search_limit,


            include=[
                "metadatas",
                "distances"
            ]
        )

        vector_ids = (
            search_results.get("ids") or [[]]
        )[0]

        metadata_rows = (
            search_results.get("metadatas") or [[]]
        )[0]

        distances = (
            search_results.get("distances") or [[]]
        )[0]

        for position, vector_id in enumerate(vector_ids):

            if position >= len(metadata_rows):
                continue

            if position >= len(distances):
                continue

            metadata = metadata_rows[position]

            if not metadata:
                continue

            chunk_id = metadata.get("chunk_id")

            if chunk_id is None:
                continue

            semantic_candidates.append({
                "chunk_id": int(chunk_id),
                "distance": float(distances[position])
            })

    # ------------------------------------------------
    # PART 2: KEYWORD SEARCH
    # ------------------------------------------------

    keyword_candidates = []

    if search_mode in ("keyword", "hybrid"):

        keyword_candidates = search_keyword_candidates(
            query=query,
            current_user=current_user,
            db=db,
            limit=max(20, top_k * 5)
        )

    # ------------------------------------------------
    # PART 3: IDENTIFY ALL CANDIDATE CHUNKS
    # ------------------------------------------------

    candidate_ids = {
        item["chunk_id"]
        for item in semantic_candidates
    }

    candidate_ids.update({
        item["chunk_id"]
        for item in keyword_candidates
    })

    if not candidate_ids:
        return []

    # ------------------------------------------------
    # PART 4: VERIFY CANDIDATES IN SQLITE
    # ------------------------------------------------

    authorized_query = (
        db.query(DocumentChunk, Document)
        .join(
            Document,
            DocumentChunk.document_id == Document.id
        )
        .filter(
            DocumentChunk.id.in_(candidate_ids),
            Document.status == "ready"
        )
    )

    # Employees can only retrieve company-wide documents.
    authorized_query = apply_document_access_filter(
        authorized_query,
        current_user
    )

    authorized_records = authorized_query.all()

    record_lookup = {}

    for chunk, document in authorized_records:

        record_lookup[chunk.id] = (
            chunk,
            document
        )

    # ------------------------------------------------
    # PART 5: APPLY RECIPROCAL RANK FUSION
    # ------------------------------------------------

    fused_results = {}

    # Create an empty result for each authorized chunk.
    for chunk_id, (chunk, document) in record_lookup.items():

        fused_results[chunk_id] = {

            "chunk_id": chunk.id,

            "document_id": document.id,

            "document_name": document.original_filename,

            "content_type": chunk.content_type,

            "content": chunk.chunk_text,

            "page_number": chunk.page_number,

            "source_label": chunk.source_label,

            "distance": None,

            "keyword_score": None,

            "semantic_rank": None,

            "keyword_rank": None,

            "keyword_terms_matched": 0,

            "keyword_query_terms": 0,

            "search_methods": [],

            "rrf_score": 0.0

        }

    # Add semantic rankings.
    for rank, candidate in enumerate(
        semantic_candidates,
        start=1
    ):

        chunk_id = candidate["chunk_id"]

        result = fused_results.get(chunk_id)

        if result is None:
            continue

        result["semantic_rank"] = rank

        result["distance"] = candidate["distance"]

        result["search_methods"].append("semantic")

        result["rrf_score"] += (
            1 / (RRF_CONSTANT + rank)
        )

    # Add keyword rankings.
    for candidate in keyword_candidates:

        chunk_id = candidate["chunk_id"]

        result = fused_results.get(chunk_id)

        if result is None:
            continue

        rank = candidate["keyword_rank"]

        result["keyword_rank"] = rank

        result["keyword_score"] = candidate["keyword_score"]

        result["keyword_terms_matched"] = (
            candidate["keyword_terms_matched"]
        )

        result["keyword_query_terms"] = (
            candidate["keyword_query_terms"]
        )

        result["search_methods"].append("keyword")

        result["rrf_score"] += (
            1 / (RRF_CONSTANT + rank)
        )

    # ------------------------------------------------
    # PART 6: SORT FINAL RESULTS
    # ------------------------------------------------

    final_results = sorted(
        fused_results.values(),
        key=lambda item: item["rrf_score"],
        reverse=True
    )

    return final_results[:top_k]