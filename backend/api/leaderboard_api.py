"""The leaderboard endpoint (docs/API_CONTRACT.md section 5B).

GET /api/v1/leaderboard?limit=20&offset=0

Ranking: current net owned area, largest first. The area that counts is the one the
player sees (rounded to 2 decimals). A tie goes to the player who reached that area
first (the older `updatedAt`), then to the smaller `publicId`. Ranks are consecutive
(1, 2, 3, ...), also when two areas are equal. Players who own nothing are not ranked.

Privacy (identity option A, decided 2026-12-09): the response has a rank, the colour,
the random public id, the area and `isMine`. It never contains the Cognito `sub`, an
email address, `ownerId` or `playerId`, and there is no name or profile. The screen
shows "You" for `isMine`.

It knows nothing about HTTP or DynamoDB. It only uses the LeaderboardReader port.
The reader returns every ranked player and the page is cut here, after sorting. That
is acceptable for the MVP table size only (see leaderboard_repository.py).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from capture_service import format_timestamp
from errors import INTERNAL_ERROR, ApiError
from ports import StorageUnavailableError


@dataclass(frozen=True)
class RankedTerritory:
    owner_id: str  # internal only, never returned
    public_id: str
    color_index: int
    area_m2: float
    updated_at: datetime  # timezone-aware


class LeaderboardReader(Protocol):
    def list_ranked_territories(self) -> list[RankedTerritory]:
        """Return the territories that own land. Raise StorageUnavailableError."""


def _unavailable() -> ApiError:
    return ApiError(503, INTERNAL_ERROR, "The service is temporarily unavailable.")


class LeaderboardService:
    def __init__(
        self,
        reader: LeaderboardReader,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._reader = reader
        self._clock = clock

    def get_leaderboard(self, player_id: str, limit: int, offset: int) -> dict:
        try:
            records = self._reader.list_ranked_territories()
        except StorageUnavailableError as error:
            raise _unavailable() from error

        ranked = sorted(
            (record for record in records if round(record.area_m2, 2) > 0),
            # Timestamps are compared as times, never as text: "…:00Z" and
            # "…:00.5Z" do not sort correctly as strings.
            key=lambda record: (
                -round(record.area_m2, 2),
                record.updated_at,
                record.public_id,
            ),
        )

        players = []
        me = None
        for rank, record in enumerate(ranked, start=1):
            is_mine = record.owner_id == player_id
            area = round(record.area_m2, 2)
            if is_mine:
                me = {"rank": rank, "areaM2": area}
            if offset < rank <= offset + limit:
                players.append(
                    {
                        "rank": rank,
                        "id": record.public_id,
                        "isMine": is_mine,
                        "colorIndex": record.color_index,
                        "areaM2": area,
                        "updatedAt": format_timestamp(record.updated_at),
                    }
                )
        return {
            "generatedAt": format_timestamp(self._clock()),
            "total": len(ranked),
            "players": players,
            "me": me,
        }
