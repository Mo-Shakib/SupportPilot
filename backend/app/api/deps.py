from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from ..auth import current_user, reviewer
from ..database import get_db
from ..models import User

Database = Annotated[Session, Depends(get_db)]
Reader = Annotated[User, Depends(current_user)]
Reviewer = Annotated[User, Depends(reviewer)]
