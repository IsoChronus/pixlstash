from collections import defaultdict
from typing import Iterable

from sqlalchemy.orm import defer
from sqlmodel import Session, select

from pixlstash.db_models.picture import Picture
from pixlstash.db_models.tag import (
    DEFAULT_SMART_SCORE_PENALIZED_TAGS,
    TAG_SENTINEL_LIKE_PATTERN,
    TAG_SENTINEL_ESCAPE_CHAR,
    Tag,
)
from pixlstash.db_models.tag_prediction import (
    PLUGIN_VERSION_SEPARATOR,
    TagPrediction,
)
from pixlstash.utils.sql_chunking import chunked

PENALISED_TAG_SET = {t.strip().lower() for t in DEFAULT_SMART_SCORE_PENALIZED_TAGS}


def recompute_anomaly_tag_uncertainty(session: Session, picture_id: int) -> None:
    """Recompute and persist ``anomaly_tag_uncertainty`` on a Picture.

    The score is computed dynamically from the model's raw confidence scores and
    the *current* ``Tag`` rows - it does not rely on ``TagPrediction.status`` so
    it stays correct whether tags were changed via the prediction workflow or
    edited directly.

    For each anomaly tag the model has scored:

    - Tag currently applied: score = ``1 - confidence``
      (human says the defect is present; the model was less than fully confident)
    - Tag not currently applied: score = ``confidence``
      (model says the defect is probably there; human hasn't accepted it)

    A higher value means a stronger disagreement between the model score and the
    current human label on at least one anomaly tag.

    Call this **after** any ``session.flush()`` that modifies ``Tag`` rows, and
    **before** ``session.commit()``, so the read sees the latest state.
    """
    recompute_anomaly_tag_uncertainties(session, [picture_id])


def recompute_anomaly_tag_uncertainties(
    session: Session, picture_ids: Iterable[int]
) -> None:
    """:func:`recompute_anomaly_tag_uncertainty` for many pictures, in batches."""
    for batch in chunked(sorted(set(picture_ids))):
        # Built-in tagger rows only (see
        # :func:`~pixlstash.db_models.tag_prediction.feeds_anomaly_score`): raw
        # confidences are not comparable across models, so letting a tagger
        # plugin's rows in here would move the smart score with no user action.
        predictions = session.exec(
            select(
                TagPrediction.picture_id, TagPrediction.tag, TagPrediction.confidence
            ).where(
                TagPrediction.picture_id.in_(batch),
                ~TagPrediction.model_version.contains(PLUGIN_VERSION_SEPARATOR),
            )
        ).all()

        applied_tags = {
            (picture_id, tag)
            for picture_id, tag in session.exec(
                select(Tag.picture_id, Tag.tag).where(
                    Tag.picture_id.in_(batch),
                    Tag.tag.is_not(None),
                    ~Tag.tag.like(
                        TAG_SENTINEL_LIKE_PATTERN, escape=TAG_SENTINEL_ESCAPE_CHAR
                    ),
                )
            ).all()
        }

        scores: dict[int, list[float]] = defaultdict(list)
        for picture_id, tag, confidence in predictions:
            if tag is None or tag.strip().lower() not in PENALISED_TAG_SET:
                continue
            if (picture_id, tag) in applied_tags:
                scores[picture_id].append(1.0 - float(confidence))
            else:
                scores[picture_id].append(float(confidence))

        for pic in session.exec(
            select(Picture)
            .options(defer(Picture.text_embedding), defer(Picture.image_embedding))
            .where(Picture.id.in_(batch))
        ).all():
            pic.anomaly_tag_uncertainty = max(scores[pic.id], default=0.0)
