"""
Phase 1 test: Pre-trained ATS scoring model. (FAILED EXPERIMENT - KEPT FOR DOCUMENTATION)

Model tested: 0xnbk/nbk-ats-semantic-v1-en
Status: ABANDONED

This script was used to evaluate using a pre-trained ATS scoring model from
Hugging Face. The model failed to load due to a pooling layer configuration
incompatibility across sentence-transformers versions 3.x and 5.x.

This file is kept as documentation of a tested approach that did not work.
The final ATS scorer uses rule-based + custom ML hybrid instead.
See: backend/training/train_ats_ml.py for the final approach.
"""

import sys
import time
from pathlib import Path
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

sys.path.insert(0, str(Path(__file__).parent.parent))
from parsers.resume_parser import ResumeParser


# Reference "ATS-friendly" resume
GOOD_RESUME_REFERENCE = """
John Smith
Email: john.smith@email.com  Phone: +1-555-123-4567
LinkedIn: linkedin.com/in/johnsmith  GitHub: github.com/johnsmith

PROFESSIONAL SUMMARY
Results-driven Software Engineer with 4 years of experience developing scalable
web applications. Reduced deployment time by 40% and improved system performance
by 60% through architectural optimization.

EXPERIENCE
Senior Software Engineer  |  Tech Corp  |  Jan 2022 - Present
- Led team of 5 engineers delivering microservices platform serving 1M+ users
- Reduced API response time by 65% through caching implementation
- Mentored 3 junior developers, accelerating their promotion timeline

Software Engineer  |  StartupCo  |  Jun 2020 - Dec 2021
- Built RESTful APIs processing 50K transactions daily using Python and Flask
- Implemented CI/CD pipeline reducing deployment errors by 80%

EDUCATION
Bachelor of Science in Computer Science | University Name | 2020
GPA: 3.8/4.0  |  Dean's List 2018, 2019, 2020

SKILLS
Programming: Python, JavaScript, Java, TypeScript, SQL
Frameworks: React, Node.js, Flask, Django
Cloud: AWS, Docker, Kubernetes, Jenkins

CERTIFICATIONS
AWS Certified Solutions Architect (2023)

ACHIEVEMENTS
Reduced infrastructure costs by 30% through architectural review
Led migration of legacy system to microservices in 6 months
"""


def main():
    start = time.time()
    print("=" * 60)
    print("Phase 1: Testing fine-tuned ATS model")
    print("Model: 0xnbk/nbk-ats-semantic-v1-en")
    print("=" * 60)
    print()

    print("Loading model (first run downloads ~125MB)...")
    try:
        model = SentenceTransformer("0xnbk/nbk-ats-semantic-v1-en")
        print("Model loaded successfully")
    except Exception as e:
        print(f"Model load FAILED: {e}")
        print()
        print("This is the correct name (verified). If it still fails, the issue is")
        print("either network or Hugging Face rate limiting. Try again or set HF_TOKEN.")
        sys.exit(1)

    print()
    print("Encoding reference 'good resume'...")
    ref_emb = model.encode(GOOD_RESUME_REFERENCE, convert_to_numpy=True).reshape(1, -1)
    print(f"  Reference embedding shape: {ref_emb.shape}")

    test_files = [
        ("test_resume.txt", "John Doe (clean IT resume)"),
        ("test_resume2.txt", "Your CS student resume"),
        ("test_resume3.txt", "Jordan accounting resume"),
        ("test_resume4.txt", "Deliberately broken resume"),
    ]

    parser = ResumeParser(verbose=False)

    print()
    print("=" * 60)
    print("ATS SCORES")
    print("=" * 60)

    results = []
    for filename, description in test_files:
        filepath = f"../data/raw/{filename}"
        result = parser.parse(filepath)
        if not result["success"]:
            print(f"\n{filename}: parse failed")
            continue

        text = result["text"]
        resume_emb = model.encode(text, convert_to_numpy=True).reshape(1, -1)
        similarity = float(cosine_similarity(ref_emb, resume_emb)[0][0])
        ats_score = max(0, min(100, similarity * 100))

        print(f"\n{filename}  ({description})")
        print(f"  Length:     {len(text)} chars")
        print(f"  Similarity: {similarity:.4f}")
        print(f"  ATS Score:  {ats_score:.2f} / 100")
        bar = "█" * int(ats_score / 2.5)
        print(f"              {bar}")

        results.append((filename, ats_score))

    print()
    print("=" * 60)
    print("ANALYSIS")
    print("=" * 60)
    print("Expected behavior:")
    print("  - test_resume4.txt (broken) should score LOWEST")
    print("  - test_resume.txt (clean IT) should score relatively high")
    print("  - test_resume2.txt and test_resume3.txt should score in the middle")
    print()
    print("Actual ordering (high to low):")
    sorted_results = sorted(results, key=lambda x: -x[1])
    for i, (name, score) in enumerate(sorted_results, 1):
        print(f"  {i}. {name}: {score:.2f}")

    print()
    print(f"Total time: {time.time() - start:.1f} seconds")


if __name__ == "__main__":
    main()
