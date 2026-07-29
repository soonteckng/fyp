"""
Stage 6: Flask API routes

Wraps the ML pipeline as REST endpoints for the frontend to consume.

Endpoints:
- GET  /api/health         - Health check
- POST /api/analyze        - Full resume analysis pipeline
"""

from ml.template_suggester import SuggestionEngine
from ml.job_matcher import JobMatcher
from ml.ats_scorer import ATSScorer
from ml.category_classifier import JobCategoryClassifier
from ml.entity_extractor import ResumeEntityExtractor
from parsers.resume_parser import ResumeParser
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Dict

from flask import Blueprint, request, jsonify
from flask_login import current_user
from werkzeug.utils import secure_filename


# Allow imports from parent backend folder
BACKEND_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(BACKEND_DIR))


# Create blueprint
api_bp = Blueprint("api", __name__, url_prefix="/api")


# Upload folder
UPLOAD_DIR = BACKEND_DIR / "data" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}


# === Global pipeline (loaded once at startup) ===
# These get initialized lazily on first request to avoid blocking app startup
_pipeline = {
    "parser": None,
    "entity_extractor": None,
    "classifier": None,
    "ats_scorer": None,
    "job_matcher": None,
    "suggester": None,
    "loaded": False,
}


def _load_pipeline():
    """Load all ML components. Called on first request."""
    if _pipeline["loaded"]:
        return

    print("[API] Loading ML pipeline (first request, takes ~30s)...")
    start = time.time()

    _pipeline["parser"] = ResumeParser(verbose=False)
    _pipeline["entity_extractor"] = ResumeEntityExtractor(verbose=False)
    _pipeline["classifier"] = JobCategoryClassifier(verbose=False)
    _pipeline["ats_scorer"] = ATSScorer(verbose=False)
    _pipeline["job_matcher"] = JobMatcher(verbose=False)
    _pipeline["suggester"] = SuggestionEngine(verbose=False)
    _pipeline["loaded"] = True

    elapsed = time.time() - start
    print(f"[API] Pipeline loaded in {elapsed:.1f}s")


def _allowed_file(filename: str) -> bool:
    return Path(filename).suffix.lower() in ALLOWED_EXTENSIONS


# === Endpoints ===

@api_bp.route("/health", methods=["GET"])
def health():
    """Health check - confirms API is running."""
    return jsonify({
        "status": "ok",
        "service": "Smart Resume Analyser API",
        "pipeline_loaded": _pipeline["loaded"],
    })


@api_bp.route("/analyze", methods=["POST"])
def analyze():
    """
    Full resume analysis pipeline.

    Request: multipart/form-data with 'file' field containing the resume
    Response: JSON with parsed entities, classification, ATS score, 
              job matches, and improvement suggestions
    """
    # === Validate request ===
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files["file"]
    if not file or not file.filename:
        return jsonify({"error": "Empty filename"}), 400

    if not _allowed_file(file.filename):
        return jsonify({
            "error": f"Unsupported file type. Allowed: {', '.join(ALLOWED_EXTENSIONS)}"
        }), 400

    # === Save uploaded file ===
    safe_name = secure_filename(file.filename)
    unique_id = uuid.uuid4().hex[:8]
    saved_name = f"{unique_id}_{safe_name}"
    saved_path = UPLOAD_DIR / saved_name
    file.save(str(saved_path))

    # === Load pipeline if not yet loaded ===
    _load_pipeline()

    try:
        # === Stage 2: Parse ===
        parsed = _pipeline["parser"].parse(str(saved_path))
        if not parsed["success"]:
            return jsonify({"error": f"Parse failed: {parsed.get('error')}"}), 500

        text = parsed["text"]

        # === Stage 3: Entity extraction ===
        entities = _pipeline["entity_extractor"].extract(text)

        # === Stage 4a: Category classification (classifier primary; LLM only
        # when uncertain). Computed once and shared with the job matcher so the
        # report, suggestions and job search all use the same final category
        # (and at most one LLM disambiguation call).
        classification = _pipeline["classifier"].classify(text, top_k=3)
        predicted_category = classification["predicted_category"]
        predictions = classification["top_3"]

        # === Stage 4b: ATS scoring ===
        ats_result = _pipeline["ats_scorer"].score(
            text, file_path=str(saved_path))

        # === Stage 4c: Job matching ===
        # SKIP_JOB_MATCHING=1 bypasses the matcher entirely (zero API calls) for
        # testing. Stages 2-5 still run normally; the jobs section returns empty.
        if os.getenv("SKIP_JOB_MATCHING") == "1":
            match_result = {
                "search_query": None,
                "total_jobs_fetched": 0,
                "sources_queried": [],
                "per_source_counts": {},
                "duplicates_removed": 0,
                "top_matches": [],
                "note": "job matching disabled (test mode)",
            }
        else:
            match_result = _pipeline["job_matcher"].match(
                text, location="Malaysia", classification=classification
            )

        # === Stage 5: Suggestions ===
        suggestion_result = _pipeline["suggester"].generate(
            ats_result, predicted_category=predicted_category, resume_text=text
        )

        # === Assemble response ===
        response = {
            "success": True,
            "file": {
                "original_name": file.filename,
                "size_bytes": saved_path.stat().st_size,
            },
            "stage2_parsing": {
                "text_length": len(text),
                "preview": text[:300] + "..." if len(text) > 300 else text,
            },
            "stage3_entities": {
                "skills": entities.get("skills", []),
                "persons": entities.get("persons", []),
                "organizations": entities.get("organizations", []),
                "locations": entities.get("locations", []),
                "dates": entities.get("dates", []),
                "contact": entities.get("contact", {}),
            },
            "stage4a_classification": {
                "predicted_category": predicted_category,
                "top_3": predictions,
                "category_source": classification["source"],       # "classifier" | "llm_assisted"
                "category_reason": classification.get("llm_reason"),
            },
            "stage4b_ats": {
                "score": ats_result["ats_score"],
                "breakdown": ats_result["breakdown"],
                "category_scores": ats_result.get("category_scores", {}),
                "issues": ats_result["issues"],
                "strengths": ats_result["strengths"],
            },
            "stage4c_jobs": {
                "search_query": match_result["search_query"],
                "total_fetched": match_result["total_jobs_fetched"],
                "sources_queried": match_result.get("sources_queried", []),
                "per_source_counts": match_result.get("per_source_counts", {}),
                "duplicates_removed": match_result.get("duplicates_removed", 0),
                "matches": match_result["top_matches"],
                "note": match_result.get("note"),
                "source_errors": match_result.get("source_errors", {}),
            },
            "stage5_suggestions": {
                "total": suggestion_result["total_suggestions"],
                "by_severity": suggestion_result["by_severity"],
                "domain_used": suggestion_result["domain_used"],
            },
        }

        # === Auto-save for logged-in users ===
        if current_user.is_authenticated:
            try:
                from models import db, Analysis
                record = Analysis(
                    user_id=current_user.id,
                    filename=file.filename,
                    ats_score=ats_result["ats_score"],
                    predicted_category=predicted_category,
                    result_json=json.dumps(response),
                )
                db.session.add(record)
                db.session.commit()
            except Exception as db_err:
                print(f"[routes] WARNING: failed to save analysis to DB: {db_err}")

        return jsonify(response)

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            "error": "Analysis failed",
            "details": str(e),
        }), 500

    finally:
        # Clean up uploaded file (optional, comment out if you want to keep them)
        try:
            saved_path.unlink()
        except Exception:
            pass


# ── Bookmark endpoints ────────────────────────────────────────────────────────

def _bm_dict(bm):
    return {
        "id": bm.id,
        "job_title": bm.job_title,
        "company": bm.company,
        "location": bm.location,
        "url": bm.url,
        "match_score": bm.match_score,
        "saved_at": bm.saved_at.isoformat() if bm.saved_at else None,
    }


@api_bp.get("/bookmarks")
def bookmarks_list():
    if not current_user.is_authenticated:
        return jsonify({"error": "Authentication required"}), 401
    from models import Bookmark
    rows = (Bookmark.query
            .filter_by(user_id=current_user.id)
            .order_by(Bookmark.saved_at.desc())
            .all())
    return jsonify([_bm_dict(r) for r in rows])


@api_bp.post("/bookmarks")
def bookmarks_create():
    if not current_user.is_authenticated:
        return jsonify({"error": "Authentication required"}), 401
    from models import db, Bookmark
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    if not url:
        return jsonify({"error": "url is required"}), 400
    existing = Bookmark.query.filter_by(user_id=current_user.id, url=url).first()
    if existing:
        return jsonify(_bm_dict(existing)), 200
    bm = Bookmark(
        user_id=current_user.id,
        job_title=data.get("job_title") or "",
        company=data.get("company") or "",
        location=data.get("location") or "",
        url=url,
        match_score=data.get("match_score"),
    )
    db.session.add(bm)
    db.session.commit()
    return jsonify(_bm_dict(bm)), 201


@api_bp.delete("/bookmarks/<int:bookmark_id>")
def bookmarks_delete(bookmark_id):
    if not current_user.is_authenticated:
        return jsonify({"error": "Authentication required"}), 401
    from models import db, Bookmark
    bm = Bookmark.query.get(bookmark_id)
    if bm is None or bm.user_id != current_user.id:
        return jsonify({"error": "Not found"}), 404
    db.session.delete(bm)
    db.session.commit()
    return jsonify({"success": True})
