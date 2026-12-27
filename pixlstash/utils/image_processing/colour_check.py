"""Find the pictures whose colours libpixlstash cannot give.

A CMYK picture needs its colour profile, and libpixlstash applies none, so its
``viewer_colours`` refuses every one.
:func:`~pixlstash.utils.image_processing.transparency.opaque_rgb` does apply it,
so such a picture is read with that. Once libpixlstash does this step itself,
this module can go.
"""

from PIL import Image

from pixlstash.pixl_logging import get_logger
from pixlstash.utils.path_utils import require_regular_file

logger = get_logger(__name__)


def needs_opaque_rgb(path: str) -> bool:
    """Say from the header of *path* whether it is a CMYK picture.

    Pixels are not decoded. A header Pillow cannot read gives False, so
    libpixlstash judges a damaged file.
    """
    try:
        require_regular_file(path)
        with Image.open(path) as img:
            return img.mode == "CMYK"
    except Exception as exc:
        # Pillow raises many types on a damaged header.
        logger.debug("Could not read the header of %s: %s", path, exc)
        # A file that could not be read just now may be readable a moment later,
        # and libpixlstash would then refuse a good CMYK picture.
        return getattr(exc, "errno", None) is not None
