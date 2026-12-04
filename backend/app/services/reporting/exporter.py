"""Reporting & Export Service: PDF, CSV, Excel (.xlsx), and JSON."""

import csv
import io
import json
from typing import Any, Dict

from openpyxl import Workbook
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas


def build_report_payload(
    session_data: Dict[str, Any],
    config_data: Dict[str, Any],
    avg_asr_confidence: float = 0.9,
    human_corrections_count: int = 0,
) -> Dict[str, Any]:
    """
    Build a structured interview report.
    Confidence scores are explicitly kept separate from judgments about a person's
    honesty, intelligence, or suitability.
    """
    summary = session_data.get("summary_json") or {}
    answers = session_data.get("answers_json") or []
    unanswered = session_data.get("unanswered_questions_json") or []

    return {
        "report_title": f"Sauti Tanzania AI — {config_data.get('title', 'Interview Report')}",
        "session_id": session_data.get("id"),
        "interview_type": config_data.get("interview_type", "general"),
        "language": config_data.get("language", "sw-TZ"),
        "participant_id": session_data.get("participant_id"),
        "status": session_data.get("status"),
        "duration_seconds": session_data.get("duration_seconds", 0.0),
        "summary": summary,
        "key_themes": summary.get("key_themes", []),
        "questions_and_answers": answers,
        "unanswered_questions": unanswered,
        "technical_metrics": {
            "transcription_confidence": round(avg_asr_confidence, 3),
            "human_corrections_count": human_corrections_count,
            "disclaimer": (
                "Transcription confidence reflects audio/ASR signal quality only. "
                "It is NOT a measure of honesty, intelligence, or suitability."
            ),
        },
        "human_review_status": session_data.get("human_review_status", "pending_human_review"),
    }


def export_report_json(report: Dict[str, Any]) -> bytes:
    return json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8")


def export_report_csv(report: Dict[str, Any]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Session ID",
            "Interview Title",
            "Question Index",
            "Question",
            "Answer",
            "Follow-up Asked",
            "Transcription Confidence (Signal Only)",
            "Human Corrections Count",
        ]
    )
    conf = report["technical_metrics"]["transcription_confidence"]
    corr = report["technical_metrics"]["human_corrections_count"]
    for qa in report.get("questions_and_answers", []):
        writer.writerow(
            [
                report.get("session_id"),
                report.get("report_title"),
                qa.get("question_index"),
                qa.get("question"),
                qa.get("answer"),
                qa.get("follow_up_asked", False),
                conf,
                corr,
            ]
        )
    return buf.getvalue().encode("utf-8")


def export_report_excel(report: Dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Interview Report"
    ws.append(["Field", "Value"])
    ws.append(["Report Title", report.get("report_title")])
    ws.append(["Session ID", report.get("session_id")])
    ws.append(["Interview Type", report.get("interview_type")])
    ws.append(["Duration (sec)", report.get("duration_seconds")])
    ws.append(["Key Themes", ", ".join(report.get("key_themes", []))])
    ws.append(
        [
            "Transcription Confidence (Signal Only)",
            report["technical_metrics"]["transcription_confidence"],
        ]
    )
    ws.append(
        [
            "Confidence Disclaimer",
            report["technical_metrics"]["disclaimer"],
        ]
    )
    ws.append(["Human Review Status", report.get("human_review_status")])

    ws_qa = wb.create_sheet("Questions & Answers")
    ws_qa.append(["Question #", "Question", "Answer", "Follow-up Asked"])
    for qa in report.get("questions_and_answers", []):
        ws_qa.append(
            [
                qa.get("question_index"),
                qa.get("question"),
                qa.get("answer"),
                str(qa.get("follow_up_asked", False)),
            ]
        )

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def export_report_pdf(report: Dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    width, height = letter
    y = height - 50

    c.setFont("Helvetica-Bold", 14)
    c.drawString(45, y, str(report.get("report_title", "Interview Report"))[:80])
    y -= 24

    c.setFont("Helvetica", 10)
    lines = [
        f"Session ID: {report.get('session_id')}",
        f"Type: {report.get('interview_type')} | Language: {report.get('language')} | Duration: {report.get('duration_seconds')}s",
        f"Key Themes: {', '.join(report.get('key_themes', []))}",
        f"Transcription Confidence (Signal Only): {report['technical_metrics']['transcription_confidence']}",
        f"Note: {report['technical_metrics']['disclaimer']}",
        f"Human Review Status: {report.get('human_review_status')}",
        "",
        "Questions & Answers:",
    ]
    for line in lines:
        c.drawString(45, y, line[:95])
        y -= 15

    for qa in report.get("questions_and_answers", []):
        if y < 80:
            c.showPage()
            y = height - 50
            c.setFont("Helvetica", 10)
        c.drawString(45, y, f"Q{qa.get('question_index', 0) + 1}: {str(qa.get('question', ''))[:85]}")
        y -= 14
        c.drawString(60, y, f"A: {str(qa.get('answer', ''))[:85]}")
        y -= 18

    c.save()
    return buf.getvalue()
