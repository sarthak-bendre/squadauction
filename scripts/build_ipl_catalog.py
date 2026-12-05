# Writes data/cricketers.json. Run from the repo root: python scripts/build_ipl_catalog.py
#
# Teams are from the IPL 2027 retention lists (Nov 2026). AUCTION = released players going into
# the Dec 2026 auction. Ratings are just my own numbers for gameplay, not real stats.

import json
import random
from pathlib import Path

IND, AUS, ENG, RSA, NZ, WI, AFG, SL = (
    "India", "Australia", "England", "South Africa", "New Zealand", "West Indies", "Afghanistan", "Sri Lanka",
)

# (name, franchise, nation, rating)
WICKETKEEPERS = [
    ("Jos Buttler", "GT", ENG, 91), ("Heinrich Klaasen", "SRH", RSA, 90), ("Nicholas Pooran", "LSG", WI, 89),
    ("Sanju Samson", "CSK", IND, 88), ("Rishabh Pant", "DC", IND, 87), ("KL Rahul", "DC", IND, 86),
    ("Phil Salt", "RCB", ENG, 86), ("Ishan Kishan", "SRH", IND, 82), ("Quinton de Kock", "MI", RSA, 81),
    ("Josh Inglis", "LSG", AUS, 80), ("Prabhsimran Singh", "PBKS", IND, 80), ("Tristan Stubbs", "DC", RSA, 80),
    ("Ryan Rickelton", "MI", RSA, 79), ("Dhruv Jurel", "RR", IND, 77), ("Jitesh Sharma", "RCB", IND, 76),
    ("Tim Seifert", "KKR", NZ, 72), ("Urvil Patel", "CSK", IND, 70), ("Donovan Ferreira", "RR", RSA, 70),
    ("Anuj Rawat", "GT", IND, 64), ("Kumar Kushagra", "GT", IND, 62),
    # more Indian keepers
    ("Abishek Porel", "AUCTION", IND, 73), ("Vishnu Vinod", "PBKS", IND, 66), ("Kartik Sharma", "CSK", IND, 66),
    ("Salil Arora", "SRH", IND, 63),
]

BATTERS = [
    ("Virat Kohli", "RCB", IND, 94), ("Shubman Gill", "GT", IND, 92), ("Suryakumar Yadav", "MI", IND, 91),
    ("Yashasvi Jaiswal", "RR", IND, 90), ("Abhishek Sharma", "SRH", IND, 90), ("Travis Head", "AUCTION", AUS, 90),
    ("Rohit Sharma", "MI", IND, 89), ("Sai Sudharsan", "GT", IND, 89), ("Shreyas Iyer", "PBKS", IND, 88),
    ("Ruturaj Gaikwad", "CSK", IND, 84), ("Tilak Varma", "MI", IND, 84), ("Priyansh Arya", "PBKS", IND, 82),
    ("Aiden Markram", "LSG", RSA, 82), ("Vaibhav Suryavanshi", "RR", IND, 81), ("Tim David", "RCB", AUS, 81),
    ("Rajat Patidar", "RCB", IND, 80), ("Dewald Brevis", "CSK", RSA, 80), ("Rinku Singh", "KKR", IND, 79),
    ("David Miller", "DC", RSA, 79), ("Finn Allen", "KKR", NZ, 77), ("Shimron Hetmyer", "AUCTION", WI, 77),
    ("Ayush Mhatre", "CSK", IND, 76), ("Shashank Singh", "PBKS", IND, 76), ("Pathum Nissanka", "AUCTION", SL, 76),
    ("Devdutt Padikkal", "RCB", IND, 75), ("Ayush Badoni", "LSG", IND, 74), ("Ashutosh Sharma", "DC", IND, 74),
    ("Angkrish Raghuvanshi", "KKR", IND, 73), ("Rovman Powell", "KKR", WI, 72), ("Abdul Samad", "LSG", IND, 72),
    ("Nehal Wadhera", "AUCTION", IND, 72), ("Aniket Verma", "SRH", IND, 70), ("Sameer Rizvi", "DC", IND, 68),
    ("Sarfaraz Khan", "CSK", IND, 68), ("Prithvi Shaw", "DC", IND, 66), ("Manish Pandey", "KKR", IND, 64),
    # more Indian batters
    ("Ajinkya Rahane", "AUCTION", IND, 74), ("Nitish Rana", "AUCTION", IND, 72), ("Shahrukh Khan", "AUCTION", IND, 71),
    ("Rahul Tripathi", "AUCTION", IND, 70), ("Karun Nair", "AUCTION", IND, 70), ("Shubham Dubey", "RR", IND, 68),
    ("Musheer Khan", "PBKS", IND, 67), ("Mukul Choudhary", "LSG", IND, 65), ("Himmat Singh", "LSG", IND, 65),
    ("Harnoor Singh", "PBKS", IND, 64), ("Sarthak Ranjan", "KKR", IND, 64), ("Akshat Raghuwanshi", "LSG", IND, 63),
    ("Aman Rao", "RR", IND, 62),
]

# (name, franchise, nation, rating, batting, bowling)
ALL_ROUNDERS = [
    ("Hardik Pandya", "PBKS", IND, 89, 84, 80), ("Sunil Narine", "KKR", WI, 88, 78, 87),
    ("Ravindra Jadeja", "RR", IND, 87, 74, 84), ("Axar Patel", "DC", IND, 86, 75, 84),
    ("Cameron Green", "KKR", AUS, 85, 82, 74), ("Mitchell Marsh", "LSG", AUS, 84, 85, 60),
    ("Marco Jansen", "PBKS", RSA, 83, 68, 83), ("Shivam Dube", "CSK", IND, 82, 84, 48),
    ("Wanindu Hasaranga", "AUCTION", SL, 82, 60, 84), ("Sam Curran", "LSG", ENG, 81, 74, 78),
    ("Krunal Pandya", "RCB", IND, 80, 68, 79), ("Washington Sundar", "GT", IND, 80, 72, 78),
    ("Liam Livingstone", "CSK", ENG, 80, 82, 60), ("Marcus Stoinis", "PBKS", AUS, 80, 80, 68),
    ("Will Jacks", "MI", ENG, 80, 80, 64), ("Rachin Ravindra", "AUCTION", NZ, 80, 81, 62),
    ("Riyan Parag", "RR", IND, 79, 81, 58), ("Mitchell Santner", "MI", NZ, 79, 62, 80),
    ("Nitish Kumar Reddy", "SRH", IND, 78, 76, 66), ("Glenn Phillips", "GT", NZ, 78, 79, 60),
    ("Azmatullah Omarzai", "PBKS", AFG, 77, 72, 74), ("Venkatesh Iyer", "RCB", IND, 76, 78, 40),
    ("Jason Holder", "GT", WI, 76, 64, 76), ("Romario Shepherd", "RCB", WI, 74, 74, 66),
    ("Shardul Thakur", "MI", IND, 73, 58, 73), ("Rahul Tewatia", "GT", IND, 72, 72, 50),
    ("Corbin Bosch", "MI", RSA, 72, 62, 72), ("Jamie Overton", "CSK", ENG, 72, 62, 72),
    # more Indian all-rounders
    ("Shahbaz Ahmed", "LSG", IND, 72, 66, 68), ("Ramandeep Singh", "KKR", IND, 71, 70, 56),
    ("Naman Dhir", "MI", IND, 71, 72, 50), ("Vipraj Nigam", "DC", IND, 71, 58, 72),
    ("R Sai Kishore", "GT", IND, 71, 50, 73), ("Harpreet Brar", "PBKS", IND, 70, 54, 71),
    ("Anukul Roy", "KKR", IND, 68, 58, 66), ("Harsh Dubey", "SRH", IND, 68, 58, 68),
    ("Jayant Yadav", "GT", IND, 67, 56, 66), ("Arshad Khan", "GT", IND, 66, 60, 64),
    ("Nishant Sindhu", "GT", IND, 66, 62, 60), ("Raj Bawa", "MI", IND, 65, 62, 60),
    ("Madhav Tiwari", "DC", IND, 64, 58, 62), ("Suryansh Shedge", "PBKS", IND, 64, 64, 52),
    ("Ramakrishna Ghosh", "CSK", IND, 63, 56, 62), ("Kanishk Chouhan", "RCB", IND, 62, 52, 62),
    ("Shivang Kumar", "SRH", IND, 61, 54, 60), ("Krains Fuletra", "SRH", IND, 60, 48, 60),
]

BOWLERS = [
    ("Jasprit Bumrah", "MI", IND, 96), ("Rashid Khan", "GT", AFG, 89), ("Varun Chakaravarthy", "KKR", IND, 89),
    ("Arshdeep Singh", "MI", IND, 88), ("Josh Hazlewood", "RCB", AUS, 88), ("Mitchell Starc", "AUCTION", AUS, 88),
    ("Pat Cummins", "SRH", AUS, 87), ("Kuldeep Yadav", "LSG", IND, 87), ("Kagiso Rabada", "GT", RSA, 86),
    ("Mohammed Siraj", "GT", IND, 85), ("Yuzvendra Chahal", "PBKS", IND, 85), ("Noor Ahmad", "CSK", AFG, 85),
    ("Trent Boult", "AUCTION", NZ, 85), ("Prasidh Krishna", "GT", IND, 84), ("Bhuvneshwar Kumar", "RCB", IND, 84),
    ("Jofra Archer", "RR", ENG, 84), ("Mohammed Shami", "RR", IND, 80), ("Harshal Patel", "GT", IND, 80),
    ("Matheesha Pathirana", "AUCTION", SL, 80), ("Ravi Bishnoi", "RR", IND, 79), ("Khaleel Ahmed", "SRH", IND, 79),
    ("Harshit Rana", "KKR", IND, 78), ("Mayank Yadav", "LSG", IND, 78), ("Lungi Ngidi", "DC", RSA, 78),
    ("Anrich Nortje", "AUCTION", RSA, 77), ("T Natarajan", "SRH", IND, 76), ("Kyle Jamieson", "DC", NZ, 76),
    ("Digvesh Rathi", "LSG", IND, 76), ("Nathan Ellis", "SRH", AUS, 76), ("Yash Dayal", "RCB", IND, 75),
    ("Sandeep Sharma", "RR", IND, 75), ("Mohsin Khan", "LSG", IND, 74), ("Mukesh Kumar", "DC", IND, 74),
    ("Vaibhav Arora", "KKR", IND, 74), ("Anshul Kamboj", "CSK", IND, 74), ("Rahul Chahar", "CSK", IND, 70),
    # more Indian bowlers
    ("Deepak Chahar", "AUCTION", IND, 77), ("Avesh Khan", "AUCTION", IND, 74), ("Tushar Deshpande", "AUCTION", IND, 72),
    ("Akash Deep", "AUCTION", IND, 72), ("Vijaykumar Vyshak", "PBKS", IND, 71), ("Suyash Sharma", "RCB", IND, 71),
    ("Ashwani Kumar", "MI", IND, 70), ("Yash Thakur", "PBKS", IND, 70), ("Umran Malik", "AUCTION", IND, 70),
    ("Ishant Sharma", "AUCTION", IND, 70), ("Jaydev Unadkat", "AUCTION", IND, 70), ("Rasikh Dar", "RCB", IND, 69),
    ("Zeeshan Ansari", "DC", IND, 68), ("Prince Yadav", "LSG", IND, 68), ("Akash Madhwal", "AUCTION", IND, 68),
    ("Mayank Markande", "AUCTION", IND, 68), ("Mukesh Choudhary", "CSK", IND, 67), ("Shreyas Gopal", "CSK", IND, 67),
    ("Kuldeep Sen", "AUCTION", IND, 67), ("Gurjapneet Singh", "CSK", IND, 66), ("Karthik Tyagi", "KKR", IND, 66),
    ("Auqib Nabi", "DC", IND, 66), ("Manav Suthar", "GT", IND, 66), ("Navdeep Saini", "AUCTION", IND, 66),
    ("Sakib Hussain", "SRH", IND, 65), ("Ashok Sharma", "GT", IND, 65), ("Vicky Ostwal", "RCB", IND, 65),
    ("Gurnoor Brar", "GT", IND, 65), ("Akash Singh", "LSG", IND, 64), ("Praful Hinge", "SRH", IND, 64),
    ("Arjun Tendulkar", "LSG", IND, 63), ("Prashant Solanki", "KKR", IND, 63), ("Raghu Sharma", "MI", IND, 63),
    ("Abhinandan Singh", "RCB", IND, 62), ("Saurabh Dubey", "KKR", IND, 62), ("Yash Punja", "RR", IND, 61),
    ("Sushant Mishra", "RR", IND, 61), ("Brijesh Sharma", "RR", IND, 60), ("Tripurana Vijay", "DC", IND, 60),
]


def tier(rating: int) -> tuple[str, int]:
    # base price in units: 2 / 1.5 / 1 crore
    if rating >= 85:
        return "ELITE", 8
    if rating >= 75:
        return "PRIME", 6
    return "CORE", 4


def entry(name, franchise, nation, rating, role, batting, bowling) -> dict:
    t, base = tier(rating)
    return {
        "name": name,
        "role": role,
        "tier": t,
        "rating": rating,
        "batting": batting,
        "bowling": bowling,
        "base_price_units": base,
        "nation": nation,
        "franchise": franchise,
        "overseas": nation != IND,
    }


def main() -> None:
    rng = random.Random(2027)
    players = []
    for name, fr, nation, r in WICKETKEEPERS:
        players.append(entry(name, fr, nation, r, "WICKETKEEPER", min(100, r + rng.randint(-2, 2)), rng.randint(0, 10)))
    for name, fr, nation, r in BATTERS:
        players.append(entry(name, fr, nation, r, "BATTER", min(100, r + rng.randint(-2, 2)), rng.randint(5, 35)))
    for name, fr, nation, r, bat, bowl in ALL_ROUNDERS:
        players.append(entry(name, fr, nation, r, "ALL_ROUNDER", bat, bowl))
    for name, fr, nation, r in BOWLERS:
        players.append(entry(name, fr, nation, r, "BOWLER", rng.randint(8, 40), min(100, r + rng.randint(-2, 2))))

    names = [p["name"] for p in players]
    assert len(names) == len(set(names)), "duplicate player"
    counts = {role: sum(p["role"] == role for p in players) for role in ("WICKETKEEPER", "ALL_ROUNDER", "BATTER", "BOWLER")}
    # need enough of each role for an 8 player room, and enough Indians with at most 4 overseas each
    assert counts["WICKETKEEPER"] >= 16 and counts["ALL_ROUNDER"] >= 24 and counts["BATTER"] >= 32 and counts["BOWLER"] >= 32, counts
    local = {role: sum(p["role"] == role and not p["overseas"] for p in players) for role in counts}
    assert local["WICKETKEEPER"] >= 11 and local["ALL_ROUNDER"] >= 16 and local["BATTER"] >= 22 and local["BOWLER"] >= 22, local

    players.sort(key=lambda p: (p["role"], -p["rating"], p["name"]))
    out = Path(__file__).resolve().parents[1] / "data" / "cricketers.json"
    out.write_text(json.dumps(players, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(players)} IPL players to {out}: {counts}")


if __name__ == "__main__":
    main()
