from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle
)
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from datetime import datetime
import random
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from datetime import datetime
import random


def generate_pdf_report(
    filename,
    probability,
    prediction,
    reasons,
    time_to_expiry,
    food_quantity,
    ngo_capacity_available,
    distance_km,
    traffic_score,
    weather_risk,
    ngo_efficiency,
    threshold
):
   
    doc = SimpleDocTemplate(filename)
    styles = getSampleStyleSheet()
    content = []

    # =========================
    # HEADER
    # =========================
    report_id = f"FR-{random.randint(100000,999999)}"

    content.append(
    Paragraph("SWATTI PDF TEST 99999", styles["Title"])
)
    content.append(Spacer(1, 10))

    content.append(Paragraph(f"Report ID: {report_id}", styles["Normal"]))
    content.append(Paragraph(
        f"Generated: {datetime.now().strftime('%d-%b-%Y %H:%M')}",
        styles["Normal"]
    ))

    content.append(Spacer(1, 15))

    # =========================
    # SUMMARY TABLE
    # =========================
    summary_table = Table([
        ["Priority Level", prediction],
        ["Urgency Probability", f"{probability:.2%}"],
        ["Threshold", f"{threshold:.2f}"]
    ])

    summary_table.setStyle(TableStyle([
        ("GRID", (0,0), (-1,-1), 0.8, colors.black),
        ("BACKGROUND", (0,0), (-1,0), colors.lightgrey),
    ]))

    content.append(summary_table)
    content.append(Spacer(1, 15))

    # =========================
    # DETAILS
    # =========================
    details_table = Table([
        ["Metric", "Value"],
        ["Time To Expiry", f"{time_to_expiry} hrs"],
        ["Food Quantity", food_quantity],
        ["NGO Capacity", ngo_capacity_available],
        ["Distance", f"{distance_km} km"],
        ["Traffic Score", traffic_score],
        ["Weather Risk", weather_risk],
        ["NGO Efficiency", ngo_efficiency],
    ])

    details_table.setStyle(TableStyle([
        ("GRID", (0,0), (-1,-1), 0.8, colors.black),
        ("BACKGROUND", (0,0), (-1,0), colors.lightgrey),
    ]))

    content.append(details_table)
    content.append(Spacer(1, 15))

    # =========================
    # AI REASONS
    # =========================
    content.append(Paragraph("AI Explanation", styles["Heading2"]))

    for r in reasons:

        clean_reason = (
            r.replace("🔴", "")
            .replace("🟠", "")
            .replace("🟡", "")
            .replace("🟢", "")
            .strip()
        )

        content.append(
            Paragraph(f"• {clean_reason}", styles["Normal"])
        )

    content.append(Spacer(1, 15))

    # =========================
    # RECOMMENDATIONS
    # =========================
    recommendations = []

    if probability > 0.8:
        recommendations.append("🚀 Immediate dispatch required")
    if traffic_score > 7:
        recommendations.append("🚧 Avoid traffic-heavy route")
    if weather_risk > 3:
        recommendations.append("🌧 Monitor weather conditions")
    if time_to_expiry < 10:
        recommendations.append("⏱ Deliver within 2 hours")

    if not recommendations:
        recommendations.append("✅ Standard delivery workflow")

    content.append(Paragraph("Recommended Actions", styles["Heading2"]))
    for rec in recommendations:

        clean_rec = (
            rec.replace("🚀", "")
            .replace("🚧", "")
            .replace("🌧", "")
            .replace("⏱", "")
            .replace("✅", "")
            .strip()
        )

        content.append(
            Paragraph(f"• {clean_rec}", styles["Normal"])
        )
    content.append(Spacer(1, 15))

    # =========================
    # EXECUTIVE SUMMARY
    # =========================
    summary = (
        f"The Food Redistribution AI system classified this donation as "
        f"{prediction}. The predicted urgency score is {probability:.2%}. "
        f"This assessment considers food expiry timelines, transportation "
        f"constraints, environmental risks, and NGO operational capacity. "
        f"The recommendation aims to maximize successful redistribution "
        f"while minimizing food waste."
    )
    content.append(Paragraph("Executive Summary", styles["Heading2"]))
    content.append(Paragraph(summary, styles["Normal"]))

    doc.build(content)

    return filename