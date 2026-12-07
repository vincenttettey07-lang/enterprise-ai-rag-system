from fastapi import APIRouter, Depends

from ..models import User
from ..auth.dependencies import get_current_user

router  = APIRouter(
    prefix = "/employee",
    tags=["Employee"]
)

@router.get("/dashboard")
def employee_dashboard(
    current_user: User = Depends(get_current_user)
):

    return{
        "message": "Welcome to employee dashboard",
        "employee_name": current_user.full_name,
        "role": current_user.role
    }
        