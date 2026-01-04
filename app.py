import os
import re
import logging
import pandas as pd
import pdfplumber
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash

# =====================================================
# FLASK APP
# =====================================================
app = Flask(__name__)
app.secret_key = "tn_police_secret_key"

# =====================================================
# PATHS
# =====================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

INPUT_DIR = os.path.join(BASE_DIR, "input_files")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
SUMMARY_DIR = os.path.join(OUTPUT_DIR, "case_summaries")

os.makedirs(INPUT_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(SUMMARY_DIR, exist_ok=True)

PROJECT_EXCEL = os.path.join(
    OUTPUT_DIR, f"TN_Police_NCRP_{datetime.now().strftime('%Y%m%d')}.xlsx"
)

# =====================================================
# LOGGING
# =====================================================
logging.basicConfig(
    filename=os.path.join(OUTPUT_DIR, "app.log"),
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

# =====================================================
# UTILITY FUNCTIONS
# =====================================================
def normalize_date(val):
    try:
        return pd.to_datetime(val, dayfirst=True).strftime("%Y-%m-%d")
    except:
        return ""

def clean_amount(val):
    try:
        return float(re.sub(r"[^\d.]", "", val))
    except:
        return 0.0

# =====================================================
# PDF PARSER
# =====================================================
def parse_pdf(pdf_path):
    data = {}

    with pdfplumber.open(pdf_path) as pdf:
        full_text = ""
        for page in pdf.pages:
            if page.extract_text():
                full_text += page.extract_text() + "\n"

    patterns = {
        "Complaint ID": r"Acknowledgement\s*Number\s*[:\-]?\s*(\d+)",
        "Complaint Date": r"Complaint\s*Date\s*([\d/]+)",
        "Incident Date": r"Incident\s*Date\s*[:\-]?\s*([\d/]+)",
        "Complainant Name": r"\nName\s+([A-Za-z ]+)",
        "Applicant Address": r"Address\s*[:\-]?\s*(.+)",
        "District": r"District\s+([A-Za-z ]+)",
        "State": r"State\s+([A-Za-z ]+)",
        "Type of Cybercrime": r"Category\s+of\s+complaint\s+([A-Za-z ]+)",
        "Amount Lost": r"Total\s+Fraudulent\s+Amount.*?[:]\s*([\d,\.]+)",
        "Suspect Number": r"(?:Mobile|Phone|Number).*?[:]\s*(\+?\d{8,15})",
        "Suspect URL": r"(https?://[^\s]+)",
        "Additional Comments": r"Remarks\s*[:\-]?\s*(.+)",
        "Current Status": r"(Under\s+Process|Complaint\s+Accepted|Closed)"
    }

    for key, pattern in patterns.items():
        match = re.search(pattern, full_text, re.IGNORECASE)
        data[key] = match.group(1).strip() if match else ""

    data["Complaint Date"] = normalize_date(data.get("Complaint Date"))
    data["Incident Date"] = normalize_date(data.get("Incident Date"))
    data["Amount Lost"] = clean_amount(data.get("Amount Lost"))
    data["Source File"] = os.path.basename(pdf_path)
    data["Last Updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    return data

# =====================================================
# CASE SUMMARY (STORY FORMAT)
# =====================================================
def generate_case_summary(row):
    cid = row["Complaint ID"]
    summary_path = os.path.join(SUMMARY_DIR, f"CASE_{cid}.txt")

    story = f"""
This case pertains to an online cyber crime complaint registered under
Acknowledgement Number {cid}. The complainant reported that the incident
occurred on {row['Incident Date']}, following which a complaint was formally
lodged on {row['Complaint Date']} through the National Cyber Crime Reporting
Portal.

The complainant, {row['Complainant Name']}, residing at
{row['Applicant Address']}, District {row['District']}, State {row['State']},
reported a cyber offence categorised as {row['Type of Cybercrime']}. The
complainant stated that a total monetary loss of INR {row['Amount Lost']}
was incurred as a result of the fraudulent activity.

During preliminary scrutiny, a suspected mobile number
{row['Suspect Number']} was identified. The complaint also refers to a
suspected fraudulent URL ({row['Suspect URL']}) which is believed to have
been used to facilitate the offence.

At present, the status of the complaint is marked as
"{row['Current Status']}". Further investigation is required to obtain
telecom records, financial transaction trails, and digital platform data
through appropriate legal channels.
"""

    with open(summary_path, "w", encoding="utf-8") as f:
        f.write(story.strip())

# =====================================================
# FLASK ROUTE
# =====================================================
@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":

        files = request.files.getlist("files")
        logging.info(f"Files received: {len(files)}")

        records = []

        for file in files:
            if file and file.filename.lower().endswith(".pdf"):
                save_path = os.path.join(INPUT_DIR, file.filename)
                file.save(save_path)

                record = parse_pdf(save_path)
                if record.get("Complaint ID"):
                    records.append(record)

        if not records:
            flash("No valid PDFs uploaded")
            return redirect(url_for("index"))

        df = pd.DataFrame(records)
        df.to_excel(PROJECT_EXCEL, index=False)

        for _, row in df.iterrows():
            generate_case_summary(row)

        flash("PDFs processed successfully. Excel and summaries generated.")
        return redirect(url_for("index"))

    return render_template("index.html")

# =====================================================
# RUN FLASK SERVER
# =====================================================
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
