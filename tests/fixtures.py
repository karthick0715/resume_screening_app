"""Test-only file builders. These synthetic documents are used by the
automated tests; they are never used by the application itself."""
from __future__ import annotations

import io
import random

import pymupdf as fitz
from docx import Document

JD_TEXT = """## Title: Data Analyst - Business Intelligence

**Location:** Pune, India (Hybrid)
**Experience Required:** 2-5 Years

### About the Role
We are looking for a Data Analyst to join our Analytics team and turn raw business data
into insights that drive decisions across Product, Marketing, Sales and Finance.

### Key Responsibilities
- Build and maintain Power BI and Tableau dashboards for business stakeholders.
- Write complex SQL queries to extract, clean and transform data.
- Perform statistical analysis and A/B testing to support product decisions.
- Define KPIs and automate recurring reports with Python.

### Required Skills
- Advanced SQL, including window functions and query optimisation.
- Advanced knowledge of Microsoft Excel, including pivot tables and Power Query.
- Hands-on experience with Power BI or Tableau.
- Strong communication and stakeholder management.

### Preferred Skills
- Python (Pandas, NumPy, Matplotlib) for data analysis and automation.
- Familiarity with Google Analytics or Looker.
- Knowledge of ETL processes and data warehousing concepts.
"""

ANALYST_SKILLS = ["SQL", "Excel", "Power BI", "Tableau", "Python", "Pandas", "Statistics",
                  "A/B Testing", "Looker", "ETL", "Google Analytics", "Power Query"]
OTHER_SKILLS = ["Java", "Spring Boot", "Kubernetes", "Docker", "React", "Node.js", "AWS",
                "Terraform", "Kafka", "Spark", "TensorFlow", "PyTorch", "OpenCV"]
FIRST = ["Aarav", "Diya", "Ishaan", "Meera", "Rahul", "Sneha", "Vikram", "Anika", "Kabir",
         "Pooja", "Rohan", "Tara", "Nikhil", "Lakshmi", "Farhan", "Zoya"]
LAST = ["Sharma", "Iyer", "Mehta", "Nair", "Reddy", "Kapoor", "Khan", "Verma", "Menon", "Das"]


def resume_text(i: int, relevance: float, seed: int = 0) -> str:
    rnd = random.Random(seed * 1000 + i)
    name = f"{rnd.choice(FIRST)} {rnd.choice(LAST)}"
    n_rel = max(0, min(len(ANALYST_SKILLS), int(round(relevance * len(ANALYST_SKILLS)))))
    skills = rnd.sample(ANALYST_SKILLS, n_rel) + rnd.sample(OTHER_SKILLS, 4)
    role = "Data Analyst" if relevance > 0.5 else "Software Engineer"
    exp = ("Built Power BI dashboards, wrote SQL queries and ran A/B tests for the sales team."
           if relevance > 0.5 else
           "Developed Java microservices with Spring Boot and deployed them on Kubernetes.")
    return f"""{name}
{role}
Pune, India | {name.lower().replace(' ', '.')}{i}@example.com | +91-98765-{i:05d}

SUMMARY
{role} with {rnd.randint(1, 9)} years of experience.

SKILLS
{', '.join(skills)}

EXPERIENCE
{role}, Example Corp (2020 - Present)
- {exp}
- Collaborated with cross-functional teams to deliver projects on time.

PROJECTS
- Project {i}: {exp}

EDUCATION
B.Tech in Computer Science, Example University, 2019

CERTIFICATIONS
- Example Certification {i}
"""


def make_docx(text: str) -> bytes:
    d = Document()
    for line in text.split("\n"):
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def make_pdf(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_textbox(fitz.Rect(40, 40, 560, 800), text, fontsize=9)
    data = doc.tobytes()
    doc.close()
    return data


def make_file(i: int, relevance: float, kind: str, seed: int = 0) -> tuple[str, bytes]:
    text = resume_text(i, relevance, seed)
    if kind == "pdf":
        return f"resume_{i:03d}.pdf", make_pdf(text)
    if kind == "docx":
        return f"resume_{i:03d}.docx", make_docx(text)
    return f"resume_{i:03d}.txt", text.encode("utf-8")
