import json
import logging

from ai.db import redis_client
from app.extensions import mongo_collection

logger = logging.getLogger(__name__)

_SCORE_CACHE_TTL = 86400


def _key(jd_id: str, company_id: int) -> str:
    return f"scores:{company_id}:{jd_id}"

# Persist ranked scores to Redis (fast) and MongoDB (durable).
def save_scores(jd_id: str, company_id: int, ranked: list) -> None:
    try:
        redis_client.setex(_key(jd_id, company_id), _SCORE_CACHE_TTL, json.dumps(ranked))
        logger.debug(f"[ScoreCache] Saved to Redis: {_key(jd_id, company_id)}")
    except Exception as e:
        logger.error(f"[ScoreCache] Redis write failed: {e}")

    for score in ranked:
        try:
            mongo_collection.update_one(
                {
                    "jd_id":       jd_id,
                    "company_id":  company_id,
                    "resume_file": score["resume"],
                },
                {"$set": {"scores": score}},
            )
        except Exception as e:
            logger.error(f"[ScoreCache] MongoDB write failed for {score['resume']}: {e}")

# Load cached scores. Returns ranked list or None if not fully cached.
def load_scores(jd_id: str, company_id: int) -> list | None:
    try:
        raw = redis_client.get(_key(jd_id, company_id))
        if raw:
            logger.debug(f"[ScoreCache] Redis hit: {_key(jd_id, company_id)}")
            return json.loads(raw)
    except Exception as e:
        logger.error(f"[ScoreCache] Redis read failed: {e}")

    try:
        all_candidates = list(mongo_collection.find(
            {"jd_id": jd_id, "company_id": company_id},
            {"scores": 1, "_id": 0},
        ))
        if not all_candidates:
            return None

        all_scored = all(c.get("scores") is not None for c in all_candidates)
        if not all_scored:
            return None

        ranked = sorted(
            [c["scores"] for c in all_candidates],
            key=lambda x: x.get("final_score", 0),
            reverse=True,
        )
        logger.debug(f"[ScoreCache] MongoDB hit: JD {jd_id} — repopulating Redis")

        try:
            redis_client.setex(_key(jd_id, company_id), _SCORE_CACHE_TTL, json.dumps(ranked))
        except Exception:
            pass

        return ranked

    except Exception as e:
        logger.error(f"[ScoreCache] MongoDB read failed: {e}")
        return None


def invalidate_scores(jd_id: str, company_id: int) -> int:

    try:
        redis_client.delete(_key(jd_id, company_id))
        logger.debug(f"[ScoreCache] Redis invalidated: {_key(jd_id, company_id)}")
    except Exception as e:
        logger.error(f"[ScoreCache] Redis delete failed: {e}")

    try:
        result = mongo_collection.update_many(
            {"jd_id": jd_id, "company_id": company_id},
            {"$set": {"scores": None}},
        )
        logger.debug(f"[ScoreCache] MongoDB invalidated {result.modified_count} docs")
        return result.modified_count
    except Exception as e:
        logger.error(f"[ScoreCache] MongoDB invalidate failed: {e}")
        return 0