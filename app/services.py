# Business rules shared by several endpoints.

from datetime import datetime 

from fastapi import HTTPException, status
from sqlalchemy import func, select  
from sqlalchemy.orm import Session 

from app.constants import PostStatus, TopicName  
from app.models import Post, Reaction, Topic, User  
from app.utils import utcnow


def is_expired(post: Post) -> bool:
    """A post is expired once its expiry time is now or in the past,
    i.e. current time >= expiry time. Both sides are naive UTC (see utils.utcnow)."""
    return post.expires_at <= utcnow()


def ensure_post_open(post: Post) -> None:
    """Raise 409 if the post has expired. Call this before ANY write on a post.
    Reading an expired post is still allowed, so reads never call this."""
    if is_expired(post):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This post has expired: it accepts no further reactions or comments",
        )


def status_clause(wanted: PostStatus, now: datetime):
    """[ADD in Step 5] The same Live/Expired rule as is_expired(), written as a SQL
    condition so the database can filter. Expired is expires_at <= now; Live is the
    opposite. Pass ONE 'now' per request so a whole list uses the same instant."""
    if wanted is PostStatus.expired:
        return Post.expires_at <= now
    return Post.expires_at > now


def find_most_active_live_post_id(db: Session, topic: TopicName, now: datetime) -> int | None:
    """[ADD in Step 6] Return the id of the most active LIVE post in a topic, or None.

    Activity = number of reactions (likes + dislikes). Comments are NOT counted.
    Ties are broken in this order:
      1. most reactions first
      2. then the newest created_at first
      3. then the lowest post_id first
    """
    # A subquery (not a join) so a post with ZERO reactions still gets a score of 0
    # and stays in the race. An inner join would silently drop those posts.
    reaction_count = (
        select(func.count(Reaction.user_id))
        .where(Reaction.post_id == Post.post_id)
        .scalar_subquery()
    )

    query = (
        select(Post.post_id)
        .where(Post.topics.any(Topic.name == topic.value))  # posts in this topic
        .where(status_clause(PostStatus.live, now)) 
        .order_by(
            reaction_count.desc(), 
            Post.created_at.desc(),  
            Post.post_id.asc(),  
        )
        .limit(1)  # only the winner
    )
    return db.scalar(query) 


def make_default_username(db: Session, email: str) -> str:
    """[ADD in Step 6b] The username given to someone who registers without one.

    It is the part of the email before the @, in lowercase, so olga@example.com becomes
    olga. If that name is taken, a number is added: olga2, olga3, and so on.
    The email itself is never used, because the username is shown publicly on posts."""
    base = email.split("@")[0].lower()[:45] 
    candidate, number = base, 2
    while db.scalar(select(User.user_id).where(User.username == candidate)) is not None:
        candidate = f"{base}{number}"
        number += 1
    return candidate