"""Keyword skill check: which skills named in the JD appear in a resume.

This is NOT part of the notebook's scoring and it never changes the ranking.
It is a transparent, literal keyword check shown next to the Match Score so a
recruiter can see which named skills a resume mentions and which it does not.
A "missing" skill means the word was not found in the resume text, not that
the candidate lacks the skill.

Matching runs on the notebook's preprocessed (lowercased) text.
"""
from __future__ import annotations

import re
from functools import lru_cache

# canonical display name -> extra spellings (the lowercased canonical name is
# always included)
SKILL_ALIASES: dict[str, list[str]] = {
    # programming languages
    "Python": [], "Java": [], "JavaScript": ["js"], "TypeScript": [], "C++": ["cpp"],
    "C#": ["c sharp"], "Go": ["golang"], "Rust": [], "Scala": [], "Kotlin": [], "Swift": [],
    "Ruby": [], "PHP": [], "R": ["r programming", "rstudio", "r studio"], "MATLAB": [],
    "SAS": [], "Perl": [], "Bash": ["shell scripting"], "PowerShell": [], "VBA": [],
    "Dart": [],
    # data & databases
    "SQL": [], "MySQL": [], "PostgreSQL": ["postgres"], "SQL Server": ["mssql", "ms sql"],
    "Oracle": [], "SQLite": [], "MongoDB": [], "Cassandra": [], "Redis": [],
    "Elasticsearch": [], "DynamoDB": [], "Snowflake": [], "BigQuery": [], "Redshift": [],
    "Databricks": [], "Teradata": [], "Neo4j": [], "NoSQL": [],
    "Data Warehousing": ["data warehouse", "data warehouses"], "ETL": ["elt"],
    "Data Modeling": ["data modelling"], "Dimensional Modeling": ["dimensional modelling", "star schema"],
    "Data Pipelines": ["data pipeline"], "Data Governance": [], "Data Quality": [],
    # big data / engineering
    "Spark": ["pyspark", "apache spark"], "Hadoop": [], "Hive": [], "Kafka": ["apache kafka"],
    "Airflow": ["apache airflow"], "dbt": [], "Flink": [], "Beam": ["apache beam"],
    "NiFi": [], "Informatica": [], "Talend": [], "SSIS": [], "Glue": ["aws glue"],
    # analytics / BI
    "Excel": ["microsoft excel", "ms excel"], "Power BI": ["powerbi"], "Tableau": [],
    "Looker": [], "Metabase": [], "Qlik": ["qlikview", "qlik sense"],
    "Google Analytics": [], "Power Query": [], "Power Pivot": [], "Pivot Tables": ["pivot table"],
    "DAX": [], "SSRS": [], "Data Visualization": ["data visualisation"], "Dashboards": ["dashboard"],
    "Statistics": ["statistical analysis", "statistical"], "A/B Testing": ["a/b testing", "ab testing"],
    "Hypothesis Testing": [], "Regression": [], "Forecasting": [], "KPI": ["kpis"],
    "Business Intelligence": [], "Data Analysis": ["data analytics"], "Data Cleaning": [],
    # python data stack / ML
    "Pandas": [], "NumPy": [], "SciPy": [], "Matplotlib": [], "Seaborn": [], "Plotly": [],
    "Scikit-learn": ["sklearn", "scikit learn"], "TensorFlow": [], "Keras": [], "PyTorch": [],
    "XGBoost": [], "LightGBM": [], "Hugging Face": ["huggingface", "transformers"],
    "OpenCV": [], "spaCy": [], "NLTK": [], "LangChain": [],
    "Machine Learning": ["ml"], "Deep Learning": [], "NLP": ["natural language processing"],
    "Computer Vision": [], "MLOps": [], "LLM": ["llms", "large language models"],
    "Generative AI": ["genai", "gen ai"], "Feature Engineering": [], "Time Series": [],
    "MLflow": [], "Jupyter": [],
    # cloud / devops
    "AWS": ["amazon web services"], "Azure": ["microsoft azure"], "GCP": ["google cloud", "google cloud platform"],
    "Docker": [], "Kubernetes": ["k8s"], "Terraform": [], "Ansible": [], "Jenkins": [],
    "CI/CD": ["ci cd", "cicd"], "Git": [], "GitHub": [], "GitLab": [], "Linux": [],
    "Lambda": ["aws lambda"], "S3": ["aws s3"], "EC2": [], "Microservices": [],
    "REST API": ["rest apis", "restful", "rest"], "GraphQL": [],
    # web
    "React": ["react.js", "reactjs"], "Angular": [], "Vue": ["vue.js", "vuejs"],
    "Node.js": ["nodejs", "node"], "Django": [], "Flask": [], "FastAPI": [], "Spring Boot": ["spring"],
    "HTML": ["html5"], "CSS": ["css3"], ".NET": ["dotnet", "asp.net"],
    # methods / soft
    "Agile": [], "Scrum": [], "Jira": [], "Confluence": [], "Stakeholder Management": [],
    "Communication": ["communication skills"], "Problem Solving": ["problem-solving"],
    "Project Management": [], "Leadership": [],
}

_BOUNDARY_L = r"(?<![a-z0-9+#])"
_BOUNDARY_R = r"(?![a-z0-9+#])"


# Words that are also ordinary English ("go to market", "excel at", "rest of
# the team"). They only count when they sit in a list: next to a comma,
# slash, colon or parenthesis.
AMBIGUOUS_TERMS = {"r", "go", "node", "rest", "spring", "glue", "lambda", "hive",
                   "beam", "swift", "oracle", "angular", "vue", "ml", "transformers"}


@lru_cache(maxsize=1)
def _patterns():
    out = []
    for canonical, aliases in SKILL_ALIASES.items():
        terms = {canonical.lower(), *[a.lower() for a in aliases]}
        alt = []
        for t in sorted(terms, key=len, reverse=True):
            esc = re.escape(t)
            if t in AMBIGUOUS_TERMS:
                alt.append(r"(?:(?<=[,/(:])\s?" + esc + "|" + esc + r"(?=\s?[,/):]))")
            else:
                alt.append(esc)
        pattern = re.compile(_BOUNDARY_L + "(?:" + "|".join(alt) + ")" + _BOUNDARY_R)
        out.append((canonical, pattern))
    return out


def find_skills(clean_text: str) -> list[str]:
    """Skills from the vocabulary that appear in already-preprocessed text."""
    if not clean_text:
        return []
    return [name for name, pat in _patterns() if pat.search(clean_text)]


def jd_skill_source(jd_sections: dict, jd_clean: str) -> str:
    """Prefer the JD's required/preferred skill sections; else the whole JD."""
    parts = [jd_sections.get(k, "") for k in ("required_skills", "preferred_skills")]
    text = "\n".join(p for p in parts if p)
    return text if text.strip() else jd_clean


def compare_skills(jd_skills: list[str], resume_clean: str) -> tuple[list[str], list[str]]:
    found = set(find_skills(resume_clean))
    matched = [s for s in jd_skills if s in found]
    missing = [s for s in jd_skills if s not in found]
    return matched, missing
