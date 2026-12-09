
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.docs import BAD_LOGIN, CONFLICT_DUPLICATE, UNAUTHORIZED  
from app.models import User
from app.schemas import LoginRequest, Token, UserCreate, UserOut  
from app.services import make_default_username  
from app.security import DUMMY_HASH, create_access_token, hash_password, verify_password

# Every route below starts with /auth.
router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register", response_model=UserOut, status_code=status.HTTP_201_CREATED,
    summary="Register a user",  
    responses=CONFLICT_DUPLICATE,
)
def register(payload: UserCreate, db: Session = Depends(get_db)):
    """Create an account. Send an email and a password. The username is optional: when it
    is left out, it becomes the part of the email before the @ (olga@example.com gives
    olga), with a number added if that name is taken. Returns the public user details
    (never the password)."""
    # Friendly pre-checks. The email column is NOCASE: A@x.com equals a@x.com.
    if db.scalar(select(User).where(User.email == payload.email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    generated = payload.username is None
    if generated:
        username = make_default_username(db, payload.email)
    else:
        username = payload.username
        if db.scalar(select(User).where(User.username == username)):
            raise HTTPException(status.HTTP_409_CONFLICT, "Username already taken")

    for _ in range(3):
        user = User(
            username=username,
            email=payload.email,
            pwd_hash=hash_password(payload.password),  # never store the plaintext
        )
        db.add(user)
        try:
            db.commit()
            break  # saved
        except IntegrityError:
            db.rollback()
            email_taken = db.scalar(select(User).where(User.email == payload.email)) is not None
            if email_taken or not generated:
                raise HTTPException(status.HTTP_409_CONFLICT, "Email or username already in use")
            username = make_default_username(db, payload.email) 
    else:  # three tries and still no luck
        raise HTTPException(status.HTTP_409_CONFLICT, "Could not register, please retry")
    db.refresh(user)  # loads user_id and the database-generated registered_at
    return user  


@router.post("/login", response_model=Token, summary="Log in", responses=BAD_LOGIN) 
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    """Send a JSON body with email and password. Returns an access token and its type."""

    user = db.scalar(select(User).where(User.email == payload.email))

    if user is None:
        verify_password(payload.password, DUMMY_HASH)  # keep response timing similar
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not verify_password(payload.password, user.pwd_hash):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return Token(
        access_token=create_access_token(user.user_id),
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.get("/me", response_model=UserOut, summary="Show the logged-in user", responses=UNAUTHORIZED)  
def read_me(current_user: User = Depends(get_current_user)):
    """Protected endpoint: returns the logged-in user. Handy for testing a token."""
    return current_user