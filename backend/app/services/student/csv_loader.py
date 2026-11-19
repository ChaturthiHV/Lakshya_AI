"""CSV datasets owned by the student module: the assessment question bank."""
from sqlalchemy.orm import Session

from app.core.csv_common import DatasetSpec, check_choice, check_required
from app.models.student.assessment import AssessmentQuestion


def _validate_question(row: dict, db: Session) -> list[tuple[str, str]]:
    from app.services.academics import public as academics

    errs = check_required(row, "question_id", "skill_id", "question", "option_a", "option_b", "option_c", "option_d")
    errs += check_choice(row, "correct_option", ("a", "b", "c", "d"))
    if row.get("skill_id") and not academics.skill_exists(db, row["skill_id"]):
        errs.append(("skill_id", f"Unknown skill_id '{row['skill_id']}'. Import skills first."))
    options = [row.get(f"option_{c}", "") for c in "abcd"]
    if len({o.lower() for o in options if o}) < len([o for o in options if o]):
        errs.append(("option_a", "Two options have the same text."))
    return errs


def _upsert_questions(db: Session, rows: list[dict]) -> int:
    from datetime import date

    for r in rows:
        obj = db.get(AssessmentQuestion, r["question_id"]) or AssessmentQuestion(question_id=r["question_id"])
        obj.skill_id, obj.question = r["skill_id"], r["question"]
        obj.option_a, obj.option_b, obj.option_c, obj.option_d = (r[f"option_{c}"] for c in "abcd")
        obj.correct_option = r["correct_option"]
        obj.source_url, obj.source_name = r["source_url"], r["source_name"]
        obj.date_checked = date.fromisoformat(r["date_checked"])
        db.add(obj)
    return len(rows)


DATASETS = {
    "quiz_questions": DatasetSpec(
        name="quiz_questions",
        required_columns=["question_id", "skill_id", "question", "option_a", "option_b", "option_c", "option_d", "correct_option"],
        validate=_validate_question,
        upsert=_upsert_questions,
        default_file="quiz/questions.csv",
    )
}
