"""Second Look: volunteers answer "Is this outline right?" and the combined answers pick which cases an expert opens.

``second_look_item`` is one check: one structure of one case, shown as three pre-rendered axial slices. Some items are
the expert outline as published (``variant`` original, ``truth`` right) and some are copies broken on purpose
(spill, fragment, missing). ``truth`` is known for every item because we planted the mistakes; ``is_gold`` marks the
ones used to score volunteers, and ``is_tutorial`` the four teaching examples. None of that ever reaches a volunteer
during the check loop (see services/second_look_store.py). ``changed_image_index`` says which of the three pictures
carries the planted mistake. ``handed_out_assignment_id`` is set when the case is sent to an expert; SET NULL so
deleting that assignment makes the case available to hand out again.

``second_look_volunteer`` is a nickname under a signed-in account. One account may hold several, which is how a local
pilot runs several testers on one laptop; the nickname is the only personal detail kept. Deleting the account removes
its volunteers and their votes (CASCADE). ``record_code`` is the code on their printed hours record, set once the
record unlocks; the real name on that printout is typed in the browser and never stored.

``second_look_vote`` is one answer. One vote per volunteer per item (the unique constraint), with an optional tapped
spot (``tap_x``/``tap_y`` are fractions 0..1 of the picture's width and height) and how long the check took.
"""

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from models.base import db
from models.job import utcnow


class SecondLookItem(db.Model):
    __tablename__ = "second_look_item"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    # One generator run; lets a run be told apart from (or replaced without touching) another.
    batch: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    # The library case number (/case/<number>) and the dataset id it opens (PanTS_00000005).
    case_number: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    case_id: Mapped[str] = mapped_column(String(32), nullable=False)
    # The segmentation file name without its extension (liver, kidney_left, ...).
    structure: Mapped[str] = mapped_column(String(64), nullable=False)
    variant: Mapped[str] = mapped_column(String(16), nullable=False)        # original|spill|fragment|missing
    truth: Mapped[str] = mapped_column(String(16), nullable=False)          # right|too_much|too_little
    is_gold: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_tutorial: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # The three axial slice indices shown, in the scan's closest-canonical (RAS) voxel order.
    slices: Mapped[list] = mapped_column(JSON, nullable=False)
    changed_image_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Three PNG paths relative to the generator's output folder (Constants.SECOND_LOOK_PATH on the server).
    image_paths: Mapped[list] = mapped_column(JSON, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Practice (tutorial) items only: the three correct-outline pictures for the same slices (paths relative to the
    # output folder, under guide/), and where the planted mistake is, {image_index, x, y, r} as fractions of the
    # picture's width. Never set on a check a volunteer is scored on; the check loop never sends them.
    correct_image_paths: Mapped[list | None] = mapped_column(JSON, nullable=True)
    marker: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    handed_out_assignment_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("annotation_assignment.id", ondelete="SET NULL"), nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    def __repr__(self) -> str:
        return f"<SecondLookItem {self.id} case={self.case_number} {self.structure}>"


class SecondLookVolunteer(db.Model):
    __tablename__ = "second_look_volunteer"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    nickname: Mapped[str] = mapped_column(String(40), nullable=False)
    tutorial_done: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # The code printed on the volunteer's hours record, so a counselor can check it on the public verify page. Random,
    # set the first time the record unlocks and never changed (services/second_look_hours.py); NULL until then.
    record_code: Mapped[str | None] = mapped_column(String(16), nullable=True, unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    def __repr__(self) -> str:
        return f"<SecondLookVolunteer {self.id} {self.nickname!r}>"


class SecondLookVote(db.Model):
    __tablename__ = "second_look_vote"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    item_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("second_look_item.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    volunteer_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("second_look_volunteer.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    answer: Mapped[str] = mapped_column(String(16), nullable=False)         # right|too_much|too_little
    tap_image_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tap_x: Mapped[float | None] = mapped_column(Float, nullable=True)
    tap_y: Mapped[float | None] = mapped_column(Float, nullable=True)
    elapsed_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # A short summary of how the pointer behaved during this check, for the care signals
    # (services/second_look_care.py). Never a recording of the movement; NULL on answers saved before it existed.
    pointer_on_images_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)   # time over the three pictures
    pointer_travel_px: Mapped[int | None] = mapped_column(Integer, nullable=True)      # how far it moved
    pointer_pauses: Mapped[int | None] = mapped_column(Integer, nullable=True)         # rests of 300 ms or more
    answer_input: Mapped[str | None] = mapped_column(String(8), nullable=True)         # mouse|touch|pen|keyboard
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    __table_args__ = (
        # One answer per volunteer per item: a second click is refused, not counted twice.
        UniqueConstraint("item_id", "volunteer_id", name="uq_second_look_vote_item_volunteer"),
    )

    def __repr__(self) -> str:
        return f"<SecondLookVote {self.answer} item={self.item_id} by={self.volunteer_id}>"
