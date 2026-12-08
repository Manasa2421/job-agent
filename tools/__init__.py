"""Collects every tool module. To add a new feature: create tools/your_feature.py
with TOOLS and FUNCTIONS, then add it to MODULES below."""
from . import (applications, daily, documents, email_sync, hiring, insights, interests, jobs, memory, outreach,
               reminders, resume_ats, wishlist)

MODULES = [interests, applications, reminders, resume_ats, daily, memory, wishlist, jobs, email_sync,
           outreach, hiring, documents, insights]

TOOLS = []
FUNCTIONS = {}
for module in MODULES:
    TOOLS.extend(module.TOOLS)
    FUNCTIONS.update(module.FUNCTIONS)


def run_tool(name: str, tool_input: dict) -> str:
    func = FUNCTIONS.get(name)
    if func is None:
        return f"Error: unknown tool '{name}'"
    try:
        return str(func(**tool_input))
    except Exception as e:
        return f"Error running {name}: {e}"
