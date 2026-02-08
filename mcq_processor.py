"""MCQ Processor — Excel reading, grouping, and deduplication logic."""

import os
import json
import logging
from typing import Optional

import pandas as pd
import tiktoken
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.cluster import AgglomerativeClustering

logger = logging.getLogger(__name__)

# Initialize model and tokenizer
_model = SentenceTransformer('all-MiniLM-L6-v2')
_tokenizer = tiktoken.get_encoding("cl100k_base")

REQUIRED_COLUMNS = {"Question", "OptionA", "OptionB", "OptionC", "OptionD", "Topic"}
OPTIONAL_COLUMNS = {"ReasoningHint"}


def load_excel(file_path: str) -> dict[str, list[dict]]:
    """Read an Excel file and return MCQs grouped by Topic.

    Args:
        file_path: Path to the Excel file.

    Returns:
        Dict mapping topic names to lists of MCQ dicts.

    Raises:
        FileNotFoundError: If the file doesn't exist.
        ValueError: If required columns are missing.
    """
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"Excel file not found: {file_path}")

    try:
        df = pd.read_excel(file_path, engine="openpyxl")
    except PermissionError:
        raise PermissionError(
            f"Could not read {file_path}. Please close it if it is open in another program."
        )
    except Exception as e:
        raise ValueError(f"Failed to read Excel file: {e}")

    df.columns = df.columns.str.strip()

    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise ValueError(
            f"Missing required columns: {missing}. "
            f"Expected: {REQUIRED_COLUMNS}"
        )

    has_hint = "ReasoningHint" in df.columns

    grouped: dict[str, list[dict]] = {}
    for topic, group in df.groupby("Topic"):
        topic_name = str(topic).strip()
        if not topic_name:
            continue

        mcqs = []
        for _, row in group.iterrows():
            mcq = {
                "question": str(row["Question"]).strip(),
                "option_a": str(row["OptionA"]).strip(),
                "option_b": str(row["OptionB"]).strip(),
                "option_c": str(row["OptionC"]).strip(),
                "option_d": str(row["OptionD"]).strip(),
            }
            if has_hint and pd.notna(row.get("ReasoningHint")):
                mcq["reasoning_hint"] = str(row["ReasoningHint"]).strip()
            mcqs.append(mcq)

        if mcqs:
            grouped[topic_name] = mcqs

    logger.info("Loaded %d topics from %s", len(grouped), file_path)
    return grouped


def deduplicate_mcqs(mcqs: list[dict], max_count: int = 25) -> list[dict]:
    """Deduplicate MCQs using Sentence-Transformers + agglomerative clustering.

    Groups similar MCQs and picks one representative per cluster,
    limiting output to max_count MCQs.

    Args:
        mcqs: List of MCQ dicts (must have 'question' key).
        max_count: Maximum number of MCQs to return (target 20-30).

    Returns:
        List of representative MCQ dicts.
    """
    if len(mcqs) <= max_count:
        return mcqs

    # Build text corpus from question + reasoning hint
    texts = []
    for m in mcqs:
        text = m["question"]
        if "reasoning_hint" in m:
            text += " " + m["reasoning_hint"]
        texts.append(text)

    # Compute dense embeddings
    embeddings = _model.encode(texts)

    # Compute cosine similarity and convert to distance
    sim_matrix = cosine_similarity(embeddings)
    distance_matrix = 1 - sim_matrix

    # Cluster MCQs
    n_clusters = max(1, min(max_count, len(mcqs)))
    clustering = AgglomerativeClustering(
        n_clusters=n_clusters,
        metric="precomputed",
        linkage="average",
    )
    labels = clustering.fit_predict(distance_matrix)

    # Pick the MCQ closest to the cluster centroid in each cluster
    representatives = []
    for cluster_id in range(n_clusters):
        indices = [i for i, lbl in enumerate(labels) if lbl == cluster_id]
        if len(indices) == 1:
            representatives.append(mcqs[indices[0]])
        else:
            # Pick the MCQ with highest average similarity to others in the cluster
            cluster_sims = sim_matrix[indices][:, indices]
            avg_sims = cluster_sims.mean(axis=1)
            best_idx = indices[avg_sims.argmax()]
            representatives.append(mcqs[best_idx])

    logger.info(
        "Deduplicated %d MCQs down to %d", len(mcqs), len(representatives)
    )
    return representatives


def count_tokens(text: str) -> int:
    """Count tokens in a string using tiktoken."""
    return len(_tokenizer.encode(text))


def build_topic_payload(topic: str, mcqs: list[dict], version: int = 1, max_tokens: int = 300) -> dict:
    """Build a token-safe JSON-serializable payload for a topic.

    Payload includes ONLY question and reasoning_hint as requested.

    Args:
        topic: Topic name.
        mcqs: List of MCQ dicts (already deduplicated).
        version: Version number for tracking.
        max_tokens: Maximum tokens allowed for the payload.

    Returns:
        Dict with topic, mcq_examples, and version.
    """
    examples = []
    current_tokens = count_tokens(json.dumps({"topic": topic, "version": version}))

    for m in mcqs:
        example = {"question": m["question"]}
        if "reasoning_hint" in m:
            example["reasoning_hint"] = m["reasoning_hint"]
        
        # Check if adding this MCQ exceeds the token limit
        item_tokens = count_tokens(json.dumps(example))
        if current_tokens + item_tokens + 2 > max_tokens: # +2 for comma and brackets approx
            break
            
        examples.append(example)
        current_tokens += item_tokens + 2

    return {
        "topic": topic,
        "mcq_examples": examples,
        "version": version
    }
