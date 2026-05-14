import logging
import os

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

_PRESIGNED_URL_EXPIRY = 3600 



_s3_client = None


def _get_client():
    global _s3_client
    if _s3_client is not None:
        return _s3_client

    endpoint   = os.getenv("B2_ENDPOINT", "")
    access_key = os.getenv("B2_ACCESS_KEY_ID")
    secret_key = os.getenv("B2_SECRET_ACCESS_KEY")

    if not all([endpoint, access_key, secret_key]):
        raise RuntimeError(
            "B2 credentials missing. Set B2_ENDPOINT, "
            "B2_ACCESS_KEY_ID, B2_SECRET_ACCESS_KEY in .env"
        )

    if not endpoint.startswith("http"):
        endpoint = f"https://{endpoint}"

    _s3_client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(signature_version="s3v4"),
    )
    return _s3_client


def _bucket() -> str:
    return os.getenv("B2_BUCKET_NAME", "hiregenie-resumes")


def _object_key(company_id: int, filename: str) -> str:
    return f"resumes/{company_id}/{filename}"


def upload_resume(file_obj, filename: str, company_id: int,
                  content_type: str = "application/octet-stream") -> str:
    key = _object_key(company_id, filename)
    try:
        _get_client().upload_fileobj(
            file_obj,
            _bucket(),
            key,
            ExtraArgs={"ContentType": content_type},
        )
        logger.info(f"[B2] Uploaded: {key}")
        return key
    except ClientError as e:
        logger.error(f"[B2] Upload failed for {key}: {e}")
        raise


def download_resume_to_disk(key: str, local_path: str) -> None:
    try:
        _get_client().download_file(_bucket(), key, local_path)
        logger.info(f"[B2] Downloaded {key} → {local_path}")
    except ClientError as e:
        logger.error(f"[B2] Download failed for {key}: {e}")
        raise

# url to see resume on parse-resume page
def get_presigned_url(key: str, expiry: int = _PRESIGNED_URL_EXPIRY) -> str:
    try:
        url = _get_client().generate_presigned_url(
            "get_object",
            Params={"Bucket": _bucket(), "Key": key},
            ExpiresIn=expiry,
        )
        return url
    except ClientError as e:
        logger.error(f"[B2] Presigned URL failed for {key}: {e}")
        raise


def delete_resume(key: str) -> None:
    try:
        _get_client().delete_object(Bucket=_bucket(), Key=key)
        logger.info(f"[B2] Deleted: {key}")
    except ClientError as e:
        logger.error(f"[B2] Delete failed for {key}: {e}")
        raise

# checks if resume exists in B2
def resume_exists(key: str) -> bool:
    try:
        _get_client().head_object(Bucket=_bucket(), Key=key)
        return True
    except ClientError:
        return False

# ── Onboarding Templates ───────────────────────────────────────────────────

def _template_key(company_id: int, filename: str) -> str:
    return f"onboarding_templates/{company_id}/{filename}"


def upload_onboarding_template(file_obj, filename: str, company_id: int,
                                content_type: str = "application/octet-stream") -> str:
    """Upload template file to B2 and return its object key."""
    key = _template_key(company_id, filename)
    try:
        _get_client().upload_fileobj(
            file_obj,
            _bucket(),
            key,
            ExtraArgs={"ContentType": content_type},
        )
        logger.info(f"[B2] Uploaded template: {key}")
        return key
    except ClientError as e:
        logger.error(f"[B2] Template upload failed for {key}: {e}")
        raise


def download_onboarding_template_bytes(key: str) -> bytes:
    """Download the template file from B2 and return raw bytes."""
    import io
    buf = io.BytesIO()
    try:
        _get_client().download_fileobj(_bucket(), key, buf)
        logger.info(f"[B2] Downloaded template: {key}")
        return buf.getvalue()
    except ClientError as e:
        logger.error(f"[B2] Template download failed for {key}: {e}")
        raise


def delete_onboarding_template(key: str) -> None:
    """Delete the template file from B2."""
    try:
        _get_client().delete_object(Bucket=_bucket(), Key=key)
        logger.info(f"[B2] Deleted template: {key}")
    except ClientError as e:
        logger.error(f"[B2] Template delete failed for {key}: {e}")
        raise


def onboarding_template_exists(key: str) -> bool:
    try:
        _get_client().head_object(Bucket=_bucket(), Key=key)
        return True
    except ClientError:
        return False