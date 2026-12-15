"""Family analytics, all for the caller's family and a ?from=&to= period."""

from fastapi import APIRouter, Depends

from famtasks_common import NotImplementedYetError, get_current_user

router = APIRouter(
    prefix="/api/analytics", tags=["analytics"], dependencies=[Depends(get_current_user)]
)


@router.get("/summary")
async def get_summary() -> None:
    raise NotImplementedYetError()


@router.get("/members")
async def get_members() -> None:
    """Per-member productivity."""
    raise NotImplementedYetError()


@router.get("/trend")
async def get_trend() -> None:
    """Created vs completed per ?period=day|week."""
    raise NotImplementedYetError()


@router.get("/report")
async def get_report() -> None:
    """CSV export: ?from=&to=&format=csv."""
    raise NotImplementedYetError()
