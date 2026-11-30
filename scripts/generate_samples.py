"""Create small fictional templates for demonstrations, never real patient records."""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
TITLES = {"claim": "HEALTHCARE CLAIM FORM", "enrollment": "MEMBER ENROLLMENT FORM", "correspondence": "PROVIDER CORRESPONDENCE"}
LABELS = {"member_id": "Member ID", "patient_name": "Patient Name", "provider_npi": "Provider NPI",
          "service_date": "Service Date", "billed_amount": "Billed Amount", "plan_id": "Plan ID",
          "effective_date": "Effective Date", "subject": "Subject"}


def cases():
    return [
        ("claim_01", "claim", {"member_id": "DEMO-M1001", "patient_name": "Fictional Member A", "provider_npi": "1234567893", "service_date": "2025-10-12", "billed_amount": "250.00"}),
        ("claim_02", "claim", {"member_id": "DEMO-M1002", "patient_name": "Fictional Member B", "provider_npi": "1234567893", "service_date": "2025-10-14", "billed_amount": "1275.50"}),
        ("enrollment_01", "enrollment", {"member_id": "DEMO-M2001", "patient_name": "Fictional Member C", "plan_id": "DEMO-P01", "effective_date": "2025-11-01"}),
        ("enrollment_02", "enrollment", {"member_id": "DEMO-M2002", "patient_name": "Fictional Member D", "plan_id": "DEMO-P02", "effective_date": "2025-12-01"}),
        ("correspondence_01", "correspondence", {"member_id": "DEMO-M3001", "patient_name": "Fictional Member E", "subject": "Request for additional claim documentation"}),
        ("correspondence_02", "correspondence", {"member_id": "DEMO-M3002", "patient_name": "Fictional Member F", "subject": "Provider address update"}),
        ("claim_missing_amount", "claim", {"member_id": "DEMO-M4001", "patient_name": "Fictional Member G", "provider_npi": "1234567893", "service_date": "2025-10-20"}),
    ]


def generate():
    SAMPLES.mkdir(exist_ok=True)
    manifest = []
    baseline = []
    for case_id, kind, fields in cases():
        lines = ["FICTIONAL SAMPLE - NO REAL PATIENT INFORMATION", "", TITLES[kind], ""]
        lines += [f"{LABELS[name]}: {value}" for name, value in fields.items()]
        lines += ["", "Created for software demonstration and testing only."]
        if kind == "correspondence":
            lines += ["Please review this fictional administrative request."]
        text = "\n".join(lines) + "\n"
        (SAMPLES / f"{case_id}.txt").write_text(text, encoding="utf-8")
        pdf = canvas.Canvas(str(SAMPLES / f"{case_id}.pdf"), pagesize=letter, invariant=1)
        pdf.setTitle("Fictional healthcare document sample")
        for index, line in enumerate(lines):
            pdf.setFont("Helvetica-Bold" if index == 2 else "Helvetica", 14 if index == 2 else 10)
            pdf.drawString(48, 740 - index * 27, line)
        pdf.save()
        manifest.append({"case_id": case_id, "file": f"{case_id}.pdf", "document_type": kind, "fields": fields})
        baseline.append({"case_id": case_id, "document_type": kind, "fields": dict(fields)})
    # Deliberately introduce a known mismatch into a SIMULATED legacy export.
    baseline[1]["fields"]["billed_amount"] = "127.50"
    (SAMPLES / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (SAMPLES / "legacy_baseline.json").write_text(json.dumps(baseline, indent=2) + "\n")
    image = Image.new("RGB", (1700, 1800), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=28)
    text = (SAMPLES / "claim_01.txt").read_text()
    draw.multiline_text((90, 100), text, fill="#222222", font=font, spacing=28)
    image.save(SAMPLES / "claim_scan.png")
    print("Created seven fictional text/PDF pairs, one raster image, labels, and a simulated baseline.")


if __name__ == "__main__":
    generate()
