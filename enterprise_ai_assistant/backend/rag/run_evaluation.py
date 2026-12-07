
import argparse
import json
import statistics
import time

from datetime import datetime, timezone
from pathlib import Path

from ..database import SessionLocal
from ..models import User

from .retrieval import search_company_knowledge
from .reranking import rerank_results
from .evaluation import evaluate_retrieval


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_DATASET = (
    PROJECT_ROOT
    / "tests"
    / "evaluation"
    / "rag_questions.json"
)

OUTPUT_DIR = (
    PROJECT_ROOT
    / "data"
    / "evaluations"
)


SEARCH_VARIANTS = {
    "semantic": {
        "mode": "semantic",
        "rerank": False
    },

    "keyword": {
        "mode": "keyword",
        "rerank": False
    },

    "hybrid": {
        "mode": "hybrid",
        "rerank": False
    },

    "hybrid_reranked": {
        "mode": "hybrid",
        "rerank": True
    }
}


def load_dataset(dataset_path: Path):

    with dataset_path.open(
        "r",
        encoding="utf-8"
    ) as file:

        dataset = json.load(file)

    if not isinstance(dataset, list) or not dataset:
        raise ValueError(
            "The evaluation dataset must be a non-empty JSON list."
        )

    for case in dataset:

        if not case.get("id") or not case.get("question"):
            raise ValueError(
                "Every test case needs an id and a question."
            )

        has_ground_truth = any([
            case.get("expected_chunk_ids"),
            case.get("expected_sources"),
            case.get("expected_document_names")
        ])

        if not has_ground_truth:
            raise ValueError(
                f"Test case {case['id']} has no expected sources."
            )

    return dataset


def run_variant(
    case: dict,
    current_user: User,
    db,
    variant_name: str,
    variant_config: dict,
    k: int
):

    start_time = time.perf_counter()

    # Retrieve a wider candidate set.
    candidates = search_company_knowledge(
        query=case["question"],
        current_user=current_user,
        db=db,
        top_k=max(20, k * 4),
        search_mode=variant_config["mode"]
    )

    # Optionally apply Cross-Encoder reranking.
    if variant_config["rerank"]:

        results = rerank_results(
            query=case["question"],
            candidates=candidates,
            top_k=k
        )

    else:

        results = candidates[:k]

    elapsed_ms = (
        time.perf_counter() - start_time
    ) * 1000

    # Calculate retrieval metrics.
    metrics = evaluate_retrieval(
        results=results,
        test_case=case,
        k=k
    )

    metrics["latency_ms"] = round(
        elapsed_ms,
        2
    )

    metrics["reranker_used"] = (
        bool(results)
        and "rerank_score" in results[0]
        if variant_config["rerank"]
        else False
    )

    return {
        "variant": variant_name,
        "test_id": case["id"],
        "question": case["question"],
        "metrics": metrics,

        # Save source identifiers for error analysis.
        "retrieved_sources": [
            {
                "chunk_id": result["chunk_id"],
                "document_id": result["document_id"],
                "document_name": result["document_name"],
                "page_number": result["page_number"]
            }
            for result in results
        ]
    }


def summarize_results(results: list):

    grouped = {}

    for result in results:

        variant = result["variant"]

        grouped.setdefault(
            variant,
            []
        ).append(result["metrics"])

    summary = {}

    for variant, metrics_list in grouped.items():

        metric_names = [
            "precision_at_k",
            "recall_at_k",
            "mrr_at_k",
            "ndcg_at_k",
            "latency_ms"
        ]

        summary[variant] = {}

        for metric_name in metric_names:

            values = [
                item[metric_name]
                for item in metrics_list
            ]

            summary[variant][metric_name] = round(
                statistics.fmean(values),
                4
            )

        summary[variant]["test_cases"] = len(
            metrics_list
        )

    return summary


def main():

    parser = argparse.ArgumentParser(
        description="Evaluate company RAG retrieval."
    )

    parser.add_argument(
        "--user-id",
        type=int,
        required=True,
        help="Database ID of the user used for retrieval."
    )

    parser.add_argument(
        "--dataset",
        type=str,
        default=str(DEFAULT_DATASET),
        help="Path to the evaluation JSON file."
    )

    parser.add_argument(
        "--k",
        type=int,
        default=5,
        help="Number of final results evaluated."
    )

    args = parser.parse_args()

    if args.k < 1 or args.k > 10:
        parser.error("--k must be between 1 and 10.")

    dataset_path = Path(args.dataset)

    if not dataset_path.is_absolute():
        dataset_path = PROJECT_ROOT / dataset_path

    dataset = load_dataset(dataset_path)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    db = SessionLocal()

    try:

        # Find the account used for evaluation.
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
                "The specified user does not exist or is inactive."
            )

        print(
            f"\nEvaluating as: {current_user.email}"
        )

        print(
            f"User role: {current_user.role}"
        )

        print(
            f"Test questions: {len(dataset)}"
        )

        evaluation_results = []

        total_runs = (
            len(dataset) * len(SEARCH_VARIANTS)
        )

        completed_runs = 0

        # Execute all search strategies.
        for case in dataset:

            print(
                f"\nQuestion: {case['id']}"
            )

            for variant_name, config in SEARCH_VARIANTS.items():

                result = run_variant(
                    case=case,
                    current_user=current_user,
                    db=db,
                    variant_name=variant_name,
                    variant_config=config,
                    k=args.k
                )

                evaluation_results.append(result)

                completed_runs += 1

                print(
                    f"  {variant_name}: "
                    f"Recall@{args.k} = "
                    f"{result['metrics']['recall_at_k']:.3f} | "
                    f"Latency = "
                    f"{result['metrics']['latency_ms']:.2f} ms "
                    f"({completed_runs}/{total_runs})"
                )

        # Calculate average performance.
        summary = summarize_results(
            evaluation_results
        )

        # Build the final report.
        report = {
            "generated_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "dataset": str(dataset_path),

            "evaluation_user": {
                "id": current_user.id,
                "role": current_user.role
            },

            "k": args.k,

            "summary": summary,

            "details": evaluation_results
        }

        timestamp = datetime.now(
            timezone.utc
        ).strftime("%Y%m%d_%H%M%S")

        report_path = (
            OUTPUT_DIR
            / f"rag_evaluation_{timestamp}.json"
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

        print("\n===== EVALUATION SUMMARY =====")

        for variant, metrics in summary.items():

            print(f"\n{variant}")

            for name, value in metrics.items():

                print(f"  {name}: {value}")

        print(
            f"\nReport saved to: {report_path}"
        )

    finally:

        db.close()


if __name__ == "__main__":
    main()
