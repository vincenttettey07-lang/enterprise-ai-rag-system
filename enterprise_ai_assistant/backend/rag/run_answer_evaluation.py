
import argparse
import json

from datetime import datetime, timezone
from pathlib import Path

from ..database import SessionLocal
from ..models import User

from .retrieval import search_company_knowledge
from .reranking import rerank_results
from .answer import generate_answer
from .answer_evaluation import evaluate_answer_quality


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATASET_PATH = (
    PROJECT_ROOT
    / "tests"
    / "evaluation"
    / "answer_quality_cases.json"
)

OUTPUT_DIR = (
    PROJECT_ROOT
    / "data"
    / "evaluations"
)


def load_evaluation_dataset(path: Path):

    with path.open(
        "r",
        encoding="utf-8"
    ) as file:

        cases = json.load(file)

    if not isinstance(cases, list) or not cases:
        raise ValueError(
            "The evaluation dataset must be a non-empty list."
        )

    for case in cases:

        required_fields = [
            "id",
            "question",
            "expected_answer",
            "answer_criteria",
            "should_abstain"
        ]

        missing = [
            field
            for field in required_fields
            if field not in case
        ]

        if missing:
            raise ValueError(
                f"Test case {case.get('id')} is missing: {missing}"
            )

    return cases


def run_one_evaluation(
    case: dict,
    current_user: User,
    db,
    top_k: int,
    use_llm_judge: bool
):

    # 1. Retrieve relevant company information.
    candidates = search_company_knowledge(
        query=case["question"],
        current_user=current_user,
        db=db,
        top_k=20,
        search_mode="hybrid"
    )

    # 2. Rerank the retrieved information.
    retrieved_results = rerank_results(
        query=case["question"],
        candidates=candidates,
        top_k=top_k
    )

    # 3. Generate an answer using retrieved evidence.
    generated = generate_answer(
        question=case["question"],
        retrieved_results=retrieved_results,
        history=[]
    )

    # 4. Evaluate answer quality.
    evaluation = evaluate_answer_quality(
        question=case["question"],
        answer=generated["answer"],
        sources=generated["sources"],
        retrieved_results=retrieved_results,
        test_case=case,
        use_llm_judge=use_llm_judge
    )

    return {
        "test_id": case["id"],

        "question": case["question"],

        "answer": generated["answer"],

        "sources": generated["sources"],

        "retrieved_chunk_count": len(
            retrieved_results
        ),

        "evaluation": evaluation
    }


def main():

    parser = argparse.ArgumentParser(
        description="Evaluate generated RAG answers."
    )

    parser.add_argument(
        "--user-id",
        type=int,
        required=True
    )

    parser.add_argument(
        "--dataset",
        type=str,
        default=str(DATASET_PATH)
    )

    parser.add_argument(
        "--top-k",
        type=int,
        default=5
    )

    parser.add_argument(
        "--with-llm-judge",
        action="store_true",
        help="Enable additional LLM answer grading."
    )

    args = parser.parse_args()

    if args.top_k < 1 or args.top_k > 10:
        parser.error("--top-k must be between 1 and 10.")

    dataset = load_evaluation_dataset(
        Path(args.dataset)
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    db = SessionLocal()

    try:

        # 1. Find the evaluation user.
        current_user = (
            db.query(User)
            .filter(
                User.id == args.user_id,
                User.is_active == True
            )
            .first()
        )

        if current_user is None:
            raise ValueError(
                "Evaluation user not found or inactive."
            )

        print(
            f"\nEvaluation user: {current_user.email}"
        )

        print(
            f"Role: {current_user.role}"
        )

        print(
            f"Questions: {len(dataset)}"
        )

        if args.with_llm_judge:
            print(
                "LLM judge: ENABLED"
            )
        else:
            print(
                "LLM judge: DISABLED"
            )

        results = []

        # 2. Evaluate each question.
        for index, case in enumerate(
            dataset,
            start=1
        ):

            print(
                f"\n[{index}/{len(dataset)}] "
                f"{case['id']}"
            )

            result = run_one_evaluation(
                case=case,
                current_user=current_user,
                db=db,
                top_k=args.top_k,
                use_llm_judge=args.with_llm_judge
            )

            results.append(result)

            evaluation = result["evaluation"]

            print(
                "  Answer generated."
            )

            print(
                "  Citation coverage:",
                evaluation["citation_coverage"]
            )

            print(
                "  Abstention correct:",
                evaluation["abstention_correct"]
            )

            if evaluation["llm_judge"]:

                judge = evaluation["llm_judge"]

                print(
                    "  Faithfulness:",
                    judge["faithfulness"],
                    "/ 5"
                )

                print(
                    "  Relevance:",
                    judge["relevance"],
                    "/ 5"
                )

                print(
                    "  Completeness:",
                    judge["completeness"],
                    "/ 5"
                )

                print(
                    "  Citation support:",
                    judge["citation_support"],
                    "/ 5"
                )

        # 3. Build the evaluation report.
        report = {
            "generated_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "evaluation_user": {
                "id": current_user.id,
                "role": current_user.role
            },

            "llm_judge_enabled": args.with_llm_judge,

            "total_test_cases": len(dataset),

            "results": results
        }

        # 4. Save the report.
        timestamp = datetime.now(
            timezone.utc
        ).strftime("%Y%m%d_%H%M%S")

        report_path = (
            OUTPUT_DIR
            / f"answer_quality_{timestamp}.json"
        )

        with report_path.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                report,
                file,
                indent=4,
                ensure_ascii=False
            )

        print(
            "\nEvaluation completed."
        )

        print(
            f"Report: {report_path}"
        )

    finally:
        db.close()


if __name__ == "__main__":
    main()
