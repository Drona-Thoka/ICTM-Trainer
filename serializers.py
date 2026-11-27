"""
serializers.py — Shape a DB row into the JSON the frontend consumes, and check
submitted answers.

Practice reads hide `answer` and `solution_text`; pass reveal=True (the check /
solution endpoints) to include them.
"""

from __future__ import annotations  # `X | None` hints on older serverless Pythons

import json
import sqlite3
from functools import lru_cache
from pathlib import PurePosixPath

import config
from difficulty import normalize
from equivalence import answers_equal
from queries import get_topics_for_problem


def _image_url(image_path: str | None, competition: str | None = None) -> str | None:
    """DB image_path ('images/AMC10A_2023_11.png') -> served URL, or None.

    Keeps any subdirectory below the bank's images/ root — the ICTM images live
    in images/ictm/, so flattening to a basename would 404 as soon as ingestion
    starts attaching those paths.

    The base is configurable so diagrams can be served straight off a CDN in
    production instead of costing a Python request each. See config.IMAGE_BASE_URL.
    """
    if not image_path:
        return None
    rel = PurePosixPath(image_path.replace("\\", "/"))
    if rel.parts and rel.parts[0] == "images":
        rel = PurePosixPath(*rel.parts[1:])
    base = "/api/images" if competition in {"ICTM", "NSML"} else config.IMAGE_BASE_URL
    return f"{base}/{rel}"


# Choices are static per problem and parsed on every read (serialize + check),
# so cache by the raw string.
@lru_cache(maxsize=2048)
def _choices(choices_json: str | None) -> dict | None:
    """Parse the stored choices ({"A": "...", ..., "E": "..."}) if present."""
    if not choices_json:
        return None
    try:
        return json.loads(choices_json)
    except (json.JSONDecodeError, TypeError):
        return None


def serialize_problem(
    conn: sqlite3.Connection, row: sqlite3.Row, reveal: bool = False
) -> dict:
    """Row -> JSON dict. problem_text/solution_text are raw LaTeX for the
    frontend to render. Hides answer/solution unless reveal=True."""
    problem_text = row["problem_text"]
    if row["problem_id"] == 7262:
        # The imported diameter is unreadable. This area ratio is scale invariant.
        # Match the damaged sentence so a corrected bank entry passes through.
        problem_text = problem_text.replace(
            " The diameter of the dart board has length $8\root{3}\frown{3}$.", ""
        )
    data = {
        "problem_id": row["problem_id"],
        "competition": row["competition"],
        "competition_name": row["competition_name"],
        "answer_format": row["answer_format"],
        "problem_text": problem_text,
        "choices": _choices(row["choices_json"]),
        "image_url": _image_url(row["image_path"], row["competition"]),
        "event": row["comp_event"],
        "year": row["comp_year"],
        "problem_number": row["comp_problem_number"],
        "difficulty": normalize(
            row["competition"], row["comp_difficulty"], row["comp_problem_number"]
        ),
        "topics": get_topics_for_problem(conn, row["problem_id"]),
    }
    if reveal:
        data["answer"] = row["answer"]
        data["solution_text"] = row["solution_text"]
    return data


def check_answer(row: sqlite3.Row, submitted: str) -> bool:
    """Is `submitted` correct for this problem?

    Multiple choice (AMC): compare the option letter, case-insensitively — accept
    either the letter ("E") or, if the student sent the value, the matching value.
    Numeric: mathematical equivalence via equivalence.answers_equal (handles
    fractions, decimals, radicals, LaTeX, scientific notation; conservative — never
    a false positive).
    """
    correct = row["answer"]
    if correct is None or submitted is None:
        return False

    submitted = str(submitted).strip()

    if row["answer_format"] == "multiple_choice":
        correct_letter = str(correct).strip().upper()
        # Accept the option letter ("E") ...
        if submitted.upper() == correct_letter:
            return True
        # ... or the value printed on that option ("12"), matched by equivalence.
        correct_value = (_choices(row["choices_json"]) or {}).get(correct_letter)
        if correct_value is not None and answers_equal(submitted, correct_value):
            return True
        return False

    return answers_equal(submitted, correct)
