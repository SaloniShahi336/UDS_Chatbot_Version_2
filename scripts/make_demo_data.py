"""Build demo_survey.csv: a small, entirely made-up survey for the public demo.

Harborview University, its colleges, campuses, and every comment below are
fictional. Comments are assembled from template phrases with a fixed random
seed, so the file is the same every time it is built. No real survey data is
used or needed.

    python scripts/make_demo_data.py
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "demo_survey.csv"
SEED = 20261228
ROWS = 900

# (college, degree names, share of rows, base chance of a yes)
COLLEGES = [
    ("School of Computing", ["BS Computer Science", "MS Data Science"], 0.22, 0.66),
    ("College of Engineering", ["BS Mechanical Engineering", "MS Civil Engineering"], 0.20, 0.62),
    ("Marlow School of Business", ["BS Business Administration", "MBA"], 0.18, 0.72),
    ("College of Health Sciences", ["BS Nursing", "MS Public Health"], 0.14, 0.58),
    ("College of Arts and Design", ["BFA Graphic Design", "MFA Film"], 0.12, 0.50),
    ("School of Law", ["JD"], 0.06, 0.44),
    ("College of Continuing Studies", ["BS Project Management", "MS Analytics"], 0.08, 0.36),
]
CAMPUSES = [("Harbor City", 0.8), ("Lakeside", 0.2)]
YEARS = list(range(2019, 2026))

# Reasons, and which colleges lean on each one more often.
REASONS = {
    "coop": [
        "the work placement program gave me two co-ops before I graduated",
        "my internship turned into a job offer",
        "the co-op cycle let me try three different industries",
        "co-op meant I graduated with a year of experience",
    ],
    "experience": [
        "the hands on projects felt like real world work experience",
        "I had industry experience that classmates from other schools did not",
        "class projects used real world data from local companies",
    ],
    "network": [
        "the alumni network answered every message I sent",
        "networking events put me in front of hiring managers",
        "the connections I made through clubs helped more than my grades",
    ],
    "reputation": [
        "the Harborview name opens doors with regional employers",
        "the school has a strong reputation in the city",
        "employers recognize the brand on my resume",
    ],
    "career": [
        "career services rewrote my resume and it worked",
        "recruiters come to campus every term",
        "the career fair was where I found my first role",
    ],
    "faculty": [
        "the professors had worked in the field and it showed",
        "small classes meant the faculty knew my name",
        "the curriculum was updated every year",
    ],
    "cost": [
        "the tuition left me with a lot of debt",
        "the pace caused real stress and burnout",
    ],
    "parity": [
        "there is no real advantage once you are in the job",
        "my friends from other schools landed the same roles",
        "a degree is a degree and the school does not matter much",
    ],
}
LEANS = {
    "School of Computing": {"coop": 3, "experience": 2},
    "College of Engineering": {"coop": 3, "faculty": 2},
    "Marlow School of Business": {"network": 3, "reputation": 2},
    "College of Health Sciences": {"experience": 3, "faculty": 2},
    "College of Arts and Design": {"faculty": 2, "network": 2, "cost": 2},
    "School of Law": {"reputation": 2, "cost": 2, "parity": 2},
    "College of Continuing Studies": {"parity": 3, "cost": 2},
}
EXTRAS = [
    "Looking back it was worth it.",
    "I would recommend it to a friend.",
    "It took time to see the benefit.",
    "This mattered most in my first job search.",
    "Other students might see it differently.",
    "",
    "",
]
OPENERS = {
    "yes": ["Yes.", "Yes,", "Absolutely.", "Definitely,", "Yes, for sure."],
    "no": ["No.", "Not really.", "No,", "Not much."],
    "mixed": ["Yes, but", "In some ways yes, but"],
    "unsure": ["Not sure.", "Hard to say,", "It depends,"],
}
SHORT = ["Yes", "No", "Co-op", "Yes, co-op", "Not sure", "The network", "n/a", "No comment"]


def pick(rng: random.Random, weighted: list[tuple], weight_at: int) -> tuple:
    """One item, chosen with the weight stored at weight_at."""
    roll = rng.random() * sum(item[weight_at] for item in weighted)
    for item in weighted:
        roll -= item[weight_at]
        if roll <= 0:
            return item
    return weighted[-1]


def reason_for(rng: random.Random, college: str, stance: str) -> str:
    if stance == "no":
        pool = ["parity"] * 4 + ["cost"] * 2
    else:
        pool = [name for name in REASONS if name not in {"parity", "cost"}]
        for name, extra in LEANS[college].items():
            if name not in {"parity", "cost"}:
                pool += [name] * extra
    return rng.choice(REASONS[rng.choice(pool)])


def comment(rng: random.Random, college: str, stance: str) -> str:
    if rng.random() < 0.06:
        return rng.choice(SHORT)
    first = reason_for(rng, college, stance)
    if stance == "mixed":
        downside = rng.choice(REASONS["cost"] + REASONS["parity"])
        body = f"{rng.choice(OPENERS['mixed'])} {first}, {downside}."
    elif stance in OPENERS:
        opener = rng.choice(OPENERS[stance])
        # After "Yes." the reason starts a new sentence; after "Yes," it continues.
        reason = first[0].upper() + first[1:] if opener.endswith(".") else first
        body = f"{opener} {reason}."
    else:
        body = f"{first[0].upper() + first[1:]}."
    if rng.random() < 0.35:
        second = reason_for(rng, college, stance if stance != "mixed" else "yes")
        if second != first:
            body += f" Also, {second}."
    extra = rng.choice(EXTRAS)
    return f"{body} {extra}".strip()


def stance_for(rng: random.Random, base: float, level: str, year: int) -> str:
    chance = base + (0.08 if level == "Undergraduate" else -0.10) + (0.05 if year >= 2022 else 0.0)
    roll = rng.random()
    if roll < 0.22:
        return "none"  # no opening yes or no
    roll = (roll - 0.22) / 0.78
    if roll < chance:
        return "yes"
    if roll < chance + 0.12:
        return "mixed"
    if roll < chance + 0.16:
        return "unsure"
    return "no"


def main() -> None:
    rng = random.Random(SEED)
    rows = []
    for number in range(1, ROWS + 1):
        college, degrees, _, base = pick(rng, COLLEGES, 2)
        degree = rng.choice(degrees)
        level = "Graduate" if degree.startswith(("MS", "MBA", "MFA", "JD")) else "Undergraduate"
        campus = pick(rng, CAMPUSES, 1)[0]
        year = rng.choice(YEARS)
        text = comment(rng, college, stance_for(rng, base, level, year))
        rows.append(
            {
                "response_id": 1000 + number,
                "cleaned_text": text,
                "year": year,
                "college": college,
                "campus": campus,
                "student_level": level,
                "degree": degree,
                "word_count": len(text.split()),
            }
        )
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} made-up comments to {OUT.name}")


if __name__ == "__main__":
    main()
