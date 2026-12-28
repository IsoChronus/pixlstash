"""#4889 with a small repair: the counts of projects, and the set list inside one project, keep the old form. Compared with #4647."""
import u4889 as whole
from _b import repair
from u4889 import BASE, METRICS, seed, run  # noqa: F401
CLAIM = "with the repair a project that holds nearly every picture is no slower than before"
repair("u4889_fix", [
    ("pixlstash/routes/projects.py", """                        PictureProjectMember.project_id.in_(listed_ids),
                        Picture.deleted.is_not(True),
""", """                        PictureProjectMember.project_id.in_(listed_ids),
                        # `IS 0`: a project can hold nearly every picture, and
                        # then the walk over the kept pictures is the short way.
                        Picture.deleted.is_(False),
"""),
    ("pixlstash/routes/picture_sets.py", """                member_conditions = [
                    PictureSetMember.set_id.in_(listed_ids),
                    Picture.deleted.is_not(True),
                ]
""", """                # From the members, except inside a project: that one can hold
                # nearly every picture, and the old way is the short one there.
                member_conditions = [
                    PictureSetMember.set_id.in_(listed_ids),
                    Picture.deleted.is_not(True)
                    if project_filter is None
                    else Picture.deleted.is_(False),
                ]
"""),
])
CASES = {k: {**whole.CASES[k], "runs": 6} for k in ("small", "large", "nearly_all")}
