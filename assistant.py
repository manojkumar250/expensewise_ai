from flask import Blueprint, g, render_template, request

from auth import login_required
from db import get_db
from services.ai_insights import (
    RuleBasedFinancialAssistant,
    build_financial_snapshot,
)


assistant_bp = Blueprint("assistant", __name__, url_prefix="/assistant")
financial_assistant = RuleBasedFinancialAssistant()


@assistant_bp.route("/", methods=("GET", "POST"))
@login_required
def index():
    question = ""
    answer = None
    error = None
    if request.method == "POST":
        question = request.form.get("question", "").strip()
        if not question:
            error = "Enter a question to ask the financial assistant."
        elif len(question) > 500:
            error = "Keep your question to 500 characters or fewer."

    snapshot = build_financial_snapshot(get_db(), g.user["id"])
    analysis = financial_assistant.analyze(snapshot)
    if request.method == "POST" and error is None:
        answer = financial_assistant.answer(question, snapshot)

    return (
        render_template(
            "assistant.html",
            snapshot=snapshot,
            analysis=analysis,
            question=question,
            answer=answer,
            error=error,
        ),
        400 if error else 200,
    )
