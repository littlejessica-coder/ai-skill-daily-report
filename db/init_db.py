"""One-time script: create tables and seed Platform rows."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from db.models import Base, Platform
from db.session import get_engine, get_session

PLATFORMS = [
    {"name": "clawhub",       "url": "https://clawhub.ai",          "scrape_interval_hours": 24},
    {"name": "skillsmp",      "url": "https://skillsmp.com",         "scrape_interval_hours": 24},
    {"name": "lobehub",       "url": "https://lobehub.com/skills",   "scrape_interval_hours": 24},
    {"name": "agentskill",    "url": "https://agentskill.sh",        "scrape_interval_hours": 24},
    {"name": "skills_sh",     "url": "https://skills.sh",            "scrape_interval_hours": 24},
    {"name": "aiskill_market","url": "https://aiskill.market",       "scrape_interval_hours": 24},
]


def init():
    engine = get_engine()
    Base.metadata.create_all(engine)
    print("Tables created.")

    with get_session() as session:
        for p in PLATFORMS:
            existing = session.query(Platform).filter_by(name=p["name"]).first()
            if not existing:
                session.add(Platform(**p, is_active=True))
                print(f"  Inserted platform: {p['name']}")
            else:
                print(f"  Already exists: {p['name']}")
    print("Platform seed complete.")


if __name__ == "__main__":
    init()
