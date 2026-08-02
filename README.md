# Smart Resume Analyser

> Final Year Project — Sunway University, BSc (Hons) Computer Science

An explainable resume analysis and job recommendation system for Malaysian job seekers. Upload a resume to get a transparent ATS compatibility score, personalised improvement suggestions, and semantically ranked job matches from live Malaysian listings.

## Features

- **Multi-format parsing** — PDF, DOCX, TXT with a fallback chain (pdfplumber → PyPDF2 → python-docx)
- **Hybrid entity extraction** — spaCy NER + PhraseMatcher against a curated 1,379-skill database + regex contact detection, with an LLM cleanup pass for mis-tagged entities
- **Job category classification** — Sentence Transformer + Logistic Regression trained on ResumeAtlas (13,389 resumes, 43 categories): 72% top-1, 86% top-3, 91% top-5. Predictions below 0.40 confidence escalate to a single LLM disambiguation call bounded to the same 43 labels, falling back to the classifier's top prediction
- **Transparent ATS scoring** — rule-based Weighted Scoring Model with 11 checks across four weighted categories (Keywords 30%, Formatting 25%, Structure 25%, Content Quality 20%). Every point traces to a specific check
- **Dual-source job matching** — JSearch and LinkedIn Job Search queried in parallel, merged, de-duplicated, ranked source-blind by cosine similarity, filterable by employment type, with per-source failure isolation
- **Personalised suggestions** — deterministic rules decide which issues exist; the LLM rewrites only the explanation, grounded in the candidate's own resume text
- **User platform** — guest mode, email registration with OTP, Google OAuth sign-in, password reset, analysis history, score-trend chart, job bookmarking

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Flask 3.x, Flask-Login, Flask-SQLAlchemy, SQLite |
| NLP | spaCy 3.8 (`en_core_web_sm`) + PhraseMatcher |
| Embeddings | Sentence Transformers (`all-MiniLM-L6-v2`), PyTorch |
| Classifier | scikit-learn (Logistic Regression) |
| LLM | Llama 3.3 70B via Groq API |
| Job data | JSearch and LinkedIn Job Search (RapidAPI) |
| Auth | Authlib (Google OAuth 2.0), Gmail SMTP for OTP |
| Frontend | HTML, CSS, JavaScript with Tailwind CSS |

## Architecture

Six-stage pipeline on `POST /api/analyze`:

The LLM is used at three bounded points (entity cleanup, low-confidence category disambiguation, suggestion wording) and degrades to deterministic fallbacks when unavailable. It never sets scores or decides whether an issue exists.

## Setup

```bash
git clone <repo-url>
python -m venv venv
.\venv\Scripts\Activate.ps1      # Windows
source venv/bin/activate         # Linux / macOS
pip install -r backend/requirements.txt
python -m spacy download en_core_web_sm
```

Create `backend/.env` (see `.env.example`):

Run:

```bash
cd backend
python app.py     # http://localhost:5000
```

Trained classifier artifacts live in `backend/models/`. If missing, retrain with `python training/train_classifier.py`.

## Project Structure

## Evaluation

- **Parsing** — 100% parse success across a 24-resume diagnostic suite (PDF, DOCX, TXT)
- **Classification** — 72% top-1, 86% top-3, 91% top-5 on a held-out ResumeAtlas test set (43 classes). The low-confidence LLM escalation path is not separately benchmarked
- **ATS scoring** — scores span 39–98 (SD 14.5); all 14 designed flaws flagged, no false positives on the five control resumes
- **Robustness** — 17-scenario weight sensitivity analysis, Spearman 0.976–0.999 against baseline, showing rankings do not depend on the exact weight values
- **Usability** — questionnaire completed by 50 participants; suggestions rated strongest, understanding of how the score is calculated rated weakest

## Known Limitations

- ATS scoring is job-description-independent, measuring general parseability rather than fit to a specific posting
- Scoring validation uses a synthetic diagnostic suite, not real labelled resumes
- Skill detection uses a closed 1,379-skill vocabulary; the LLM cleanup pass mitigates but does not remove this
- Entity extraction has known organisation/location false positives and no entity-level precision/recall evaluation
- Job relevance is not measured with information-retrieval metrics such as Precision@K
- The LinkedIn free tier limits both requests and returned records per month; the system caches per source and degrades to JSearch-only on exhaustion
- LLM features require the Groq API to be reachable, with template fallbacks otherwise

## References

- Heakl, A. et al. (2024). *ResumeAtlas: Revisiting Resume Classification with Large-Scale Datasets and Large Language Models* — training dataset
- Fuller, J., Raman, M., Sage-Gavin, E., & Hines, K. (2021). *Hidden Workers: Untapped Talent* [White paper]. Harvard Business School & Accenture
- Bhoir, N. et al. (2023). *Resume Parser using hybrid approach to enhance the efficiency of Automated Recruitment Processes*
- Kinger, S. et al. (2024). *Towards smarter hiring: resume parsing and ranking with YOLOv5 and DistilBERT*

## License

Academic project submitted for Capstone Project 2, Sunway University. All rights reserved.
