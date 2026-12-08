"""Sorts job titles into 'Data Engineer & AI Data Engineer' vs other roles."""

DATA_ROLE_WORDS = [
    "data engineer", "data engineering", "ai data", "ml data", "etl", "elt", "big data", "data platform",
    "data pipeline", "data infrastructure", "data integration", "analytics engineer", "lakehouse",
    "databricks", "data warehouse", "data architect",
]
DATA_SECTION = "🎯 Data Engineer & AI Data Engineer"
ALL_SECTION = "📋 All roles"


def is_data_role(title: str) -> bool:
    t = (title or "").lower()
    return any(w in t for w in DATA_ROLE_WORDS)
