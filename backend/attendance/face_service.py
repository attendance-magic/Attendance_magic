"""
Server-side face matching with AWS Rekognition.

How it works:
- At registration, the student's face is added ("indexed") to a Rekognition
  face collection. Rekognition returns a FaceId, which we save on the Student.
- At attendance, the photo from the phone is searched against the collection.
  The best match (above FACE_MATCH_THRESHOLD) tells us which student it is.

The phone never decides who the student is, so attendance can't be faked by
sending someone else's roll number.

Settings (environment variables):
    AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY   credentials of an IAM user
    AWS_REGION                                 e.g. ap-south-1 (Mumbai)
    AWS_REKOGNITION_COLLECTION                 default: attendance-magic-students
    FACE_MATCH_THRESHOLD                       default: 90 (percent similarity)

If the credentials are not set, is_enabled() is False and the app keeps using
the old on-phone face check.
"""

import base64
import io
import re
from functools import lru_cache

from decouple import config


class FaceError(Exception):
    """A problem the student can fix (no face, two faces, blurry photo...)."""


def _setting(name, default=None):
    return config(name, default=default)


def is_enabled():
    return bool(
        _setting("AWS_ACCESS_KEY_ID")
        and _setting("AWS_SECRET_ACCESS_KEY")
        and _setting("AWS_REGION")
    )


def collection_id():
    return _setting("AWS_REKOGNITION_COLLECTION", "attendance-magic-students")


def match_threshold():
    return float(_setting("FACE_MATCH_THRESHOLD", 90))


@lru_cache(maxsize=1)
def _client():
    import boto3

    return boto3.client(
        "rekognition",
        region_name=_setting("AWS_REGION"),
        aws_access_key_id=_setting("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=_setting("AWS_SECRET_ACCESS_KEY"),
    )


def _error_code(error):
    response = getattr(error, "response", None) or {}
    return response.get("Error", {}).get("Code", "")


# ---------------------------------------------------------------------------
# Image handling
# ---------------------------------------------------------------------------

MAX_SIDE = 1280


def image_bytes_from_data_url(data):
    """Turn a 'data:image/jpeg;base64,...' string (or raw bytes) into a JPEG
    Rekognition accepts: upright, RGB, at most 1280px on the long side."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    if isinstance(data, (bytes, bytearray)):
        raw = bytes(data)
    else:
        if not data or not isinstance(data, str):
            raise FaceError("Face photo is missing.")
        encoded = data.split(",", 1)[1] if data.startswith("data:") else data
        try:
            raw = base64.b64decode(encoded, validate=False)
        except Exception:
            raise FaceError("Face photo could not be read. Please take it again.")

    try:
        image = Image.open(io.BytesIO(raw))
        image = ImageOps.exif_transpose(image).convert("RGB")
    except (UnidentifiedImageError, OSError):
        raise FaceError("Face photo could not be read. Please take it again.")

    image.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=90)
    return out.getvalue()


def _external_id(roll_number):
    # Rekognition allows only [a-zA-Z0-9_.\-:] in ExternalImageId
    return re.sub(r"[^a-zA-Z0-9_.\-:]", "_", roll_number)[:255] or "student"


# ---------------------------------------------------------------------------
# Rekognition calls
# ---------------------------------------------------------------------------

def ensure_collection():
    client = _client()
    try:
        client.create_collection(CollectionId=collection_id())
    except Exception as error:
        if _error_code(error) != "ResourceAlreadyExistsException":
            raise


def search_face(image_bytes):
    """Return (face_id, similarity) of the best match, or None if nobody matches.
    Raises FaceError if there is no usable face in the photo."""
    client = _client()
    try:
        result = client.search_faces_by_image(
            CollectionId=collection_id(),
            Image={"Bytes": image_bytes},
            MaxFaces=1,
            FaceMatchThreshold=match_threshold(),
            QualityFilter="AUTO",
        )
    except Exception as error:
        code = _error_code(error)
        if code == "InvalidParameterException":
            # Rekognition's answer when it finds no face in the image
            raise FaceError(
                "No clear face found. Face the camera in good light and try again."
            )
        if code == "ResourceNotFoundException":
            # Collection not created yet, so nobody can be registered
            return None
        raise

    matches = result.get("FaceMatches") or []
    if not matches:
        return None

    best = matches[0]
    return best["Face"]["FaceId"], best["Similarity"]


def index_face(image_bytes, roll_number):
    """Add the student's face to the collection and return its FaceId."""
    ensure_collection()
    client = _client()

    result = client.index_faces(
        CollectionId=collection_id(),
        Image={"Bytes": image_bytes},
        ExternalImageId=_external_id(roll_number),
        MaxFaces=1,
        QualityFilter="AUTO",
        DetectionAttributes=["DEFAULT"],
    )

    unindexed_reasons = {
        reason
        for face in result.get("UnindexedFaces") or []
        for reason in face.get("Reasons") or []
    }

    records = result.get("FaceRecords") or []

    if "EXCEEDS_MAX_FACES" in unindexed_reasons:
        # More than one face in the photo; remove what was added
        delete_faces([r["Face"]["FaceId"] for r in records])
        raise FaceError("Only your face should be in the photo. Please retake it.")

    if not records:
        if unindexed_reasons & {"LOW_BRIGHTNESS", "LOW_SHARPNESS", "LOW_CONFIDENCE", "SMALL_BOUNDING_BOX", "EXTREME_POSE"}:
            raise FaceError(
                "Photo is not clear enough. Face the camera straight, in good light, and retake it."
            )
        raise FaceError("No clear face found. Please retake the photo.")

    return records[0]["Face"]["FaceId"]


def delete_faces(face_ids):
    face_ids = [f for f in face_ids if f]
    if not face_ids:
        return
    _client().delete_faces(CollectionId=collection_id(), FaceIds=face_ids)
