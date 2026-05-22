import os

base_dir = os.path.join(os.path.dirname(
    os.path.abspath(__file__)), "..", "data", "processed")

# pyresparser's skills.csv stores all skills as comma-separated values on one line
# (column headers, not data rows), so read the raw content and split on commas/newlines
with open(os.path.join(base_dir, "skills_base.csv"), "r", encoding="utf-8", errors="ignore") as f:
    content = f.read()
base_skills = [s.strip() for s in content.replace("\n", ",").split(",") if s.strip()]

with open(os.path.join(base_dir, "skills_malaysia.txt"), "r", encoding="utf-8") as f:
    malaysia_skills = [line.strip()
                       for line in f if line.strip() and not line.startswith("#")]

with open(os.path.join(base_dir, "skills_custom.txt"), "r", encoding="utf-8") as f:
    custom_skills = [line.strip() for line in f if line.strip()
                     and not line.startswith("#")]

all_skills = base_skills + malaysia_skills + custom_skills
seen = set()
unique_skills = []
for skill in all_skills:
    key = skill.lower()
    if key not in seen and len(skill) >= 2:
        seen.add(key)
        unique_skills.append(skill)

unique_skills.sort(key=lambda x: x.lower())

output_path = os.path.join(base_dir, "skills_combined.txt")
with open(output_path, "w", encoding="utf-8") as f:
    f.write("# Combined skills database\n")
    f.write(
        f"# Sources: pyresparser ({len(base_skills)}), Malaysian ({len(malaysia_skills)}), custom ({len(custom_skills)})\n")
    f.write(f"# Total unique: {len(unique_skills)}\n\n")
    for skill in unique_skills:
        f.write(skill + "\n")

print(f"Combined {len(unique_skills)} unique skills")
print(f"  pyresparser: {len(base_skills)}")
print(f"  Malaysian: {len(malaysia_skills)}")
print(f"  custom: {len(custom_skills)}")
print(f"  duplicates removed: {len(all_skills) - len(unique_skills)}")
