import logging

from fastapi import (
    APIRouter,
    Depends,
    HTTPException
)

from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..schemas import KnowledgeSearchRequest
from .reranking import rerank_results
from ..auth.dependencies import get_current_user, require_permission

from .retrieval import search_company_knowledge

router = APIRouter(
    prefix="/knowledge",
    tags=["Company Knowledge"]
)

@router.post("/search")
def search_knowledge(
    request: KnowledgeSearchRequest,
    current_user: User = Depends(require_permission("knowledge.search")),
    db: Session = Depends(get_db)
):

    try:

        # Retrieve a wider set of candidates.
        candidates = search_company_knowledge(
            query=request.query,
            current_user=current_user,
            db=db,
            top_k=max(20, request.top_k * 4)
        )

        # Rerank and return the requested number.
        results = rerank_results(
            query=request.query,
            candidates=candidates,
            top_k=request.top_k
        )

        return {
            "query": request.query,
            "results_count": len(results),
            "results": results
        }

    except ValueError as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )

    except PermissionError:

        raise HTTPException(
            status_code=403,
            detail="You are not authorized to search this knowledge base."
        )

    except Exception:

        logging.exception(
            "Knowledge retrieval failed for user %s",
            current_user.id
        )

        raise HTTPException(
            status_code=503,
            detail="Knowledge search is temporarily unavailable."
        )