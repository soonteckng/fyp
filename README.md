# Smart Resume Analyser

> Final Year Project — Sunway University BSc Computer Science

An AI-powered resume analysis and job recommendation system tailored for Malaysian job seekers.

## Features

- **Multi-format Parser** — PDF, DOCX, TXT resume upload
- **Hybrid Entity Extraction** — spaCy NER + curated 1,379-skill database
- **Job Category Classification** — Sentence Transformer + Logistic Regression trained on 13,389 resumes (72% top-1, 86% top-3 accuracy)
- **ATS Compliance Scoring** — Rule-based engine with 10 industry-sourced checks + ML correction layer
- **Job Matching** — Real-time Malaysian job recommendations via JSearch API with semantic similarity ranking
- **Improvement Suggestions** — Domain-aware suggestions with industry-sourced citations

## Tech Stack

- Python 3.11
- spaCy 3.8 (en_core_web_sm)
- Sentence Transformers (all-MiniLM-L6-v2)
- scikit-learn (Logistic Regression, Gradient Boosting)
- PyTorch (transformer backbone)
- JSearch API (job listings)

## Project Status

End-to-end working pipeline. See commit history for development progress.

## Setup

1. Clone the repository
2. Create Python 3.11 virtual environment: `python -m venv venv`
3. Activate: `.\venv\Scripts\Activate.ps1` (Windows) or `source venv/bin/activate` (Linux/Mac)
4. Install dependencies: `pip install -r requirements.txt`
5. Download spaCy model: `python -m spacy download en_core_web_sm`
6. Create `.env` file with `RAPIDAPI_KEY=your_key_here`
7. Run any module from `backend/`: e.g., `python ml/category_classifier.py data/raw/test_resume.txt`

## Architecture

Stage 1: Input → Stage 2: Parsing → Stage 3: Entity Extraction →
Stage 4a: Classification | Stage 4b: ATS Scoring | Stage 4c: Job Matching →
Stage 5: Suggestions → Stage 6: Dashboard (in progress)

## References

- Heakl A. et al. (2024) ResumeAtlas: Revisiting Resume Classification with Large-Scale Datasets and Large Language Models
- Akhtar N. et al. (2025) AI-Driven Intelligent Resume Recommendation Engine
- Surve R. et al. (2024) Job Analista: A Smart Resume Analyser and Recommendation System
- Abhishek K.L. et al. (2025) Developing an Intelligent Resume Screening Tool With AI-Driven Analysis

## License

Academic project. All rights reserved.
