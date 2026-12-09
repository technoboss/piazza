# Read-only: the four topics are fixed and seeded at startup.
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants import TopicName  
from app.database import get_db
from app.deps import get_current_user
from app.docs import UNAUTHORIZED  
from app.models import Topic, User
from app.routers.posts import load_post, to_post_out  
from app.schemas import PostOut, TopicOut 
from app.services import find_most_active_live_post_id 
from app.utils import utcnow 

router = APIRouter(prefix="/topics", tags=["topics"])


@router.get("", response_model=list[TopicOut], summary="List the topics", responses=UNAUTHORIZED)  # [CHANGE in Step 6]
def list_topics(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),  # token required
):
    return db.scalars(select(Topic).order_by(Topic.topic_id)).all()


# The most active live post in one topic.
# A topic that is not one of the four names fails validation (422) before this runs.
@router.get(
    "/{topic}/most-active", response_model=list[PostOut],
    summary="Retrieve the most-active live post",  
    responses=UNAUTHORIZED,
)
def most_active_post(
    topic: TopicName,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),  
):
    """Always returns a list: one post when the topic has a live post, an empty list
    when it has none. An empty topic is a normal answer, not an error, so no 404."""
    post_id = find_most_active_live_post_id(db, topic, utcnow())
    if post_id is None:
        return []
    return [to_post_out(load_post(db, post_id))]  # same shape as every other post response