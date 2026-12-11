-- Piazza database schema (SQLite)

PRAGMA foreign_keys = ON;

-- A registered person. Email is case insensitive and unique.
CREATE TABLE users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    pwd_hash TEXT NOT NULL UNIQUE,
    registered_at TEXT NOT NULL DEFAULT (datetime('now'))
                  CHECK (datetime(registered_at) IS NOT NULL)
);

-- A subject area such as Tech or Health. 
-- Names are case insensitive and unique.
CREATE TABLE topic (
    topic_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description TEXT NOT NULL
);

-- relationship: user publishes post (1:N)
-- A post has no topic_id column: topics are linked through post_topic (M:N).
CREATE TABLE post (
    post_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(user_id),
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
               CHECK (datetime(created_at) IS NOT NULL),
    expires_at TEXT NOT NULL
               CHECK (datetime(expires_at) IS NOT NULL),
    -- a post must expire after it is created
    CHECK (expires_at > created_at)
);

-- relationship: topic categorizes post (M:N)
-- One row per (post, topic) pair. The composite key stops duplicates.
CREATE TABLE post_topic (
    post_id INTEGER NOT NULL REFERENCES post(post_id),
    topic_id INTEGER NOT NULL REFERENCES topic(topic_id),
    PRIMARY KEY (post_id, topic_id)
);

-- relationships: post has comment (1:N), user writes comment (1:N)
CREATE TABLE comment (
    comment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL REFERENCES post(post_id),
    user_id INTEGER NOT NULL REFERENCES users(user_id),
    body TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
               CHECK (datetime(created_at) IS NOT NULL)
);

-- relationship: user reacts to post (M:N), with attributes type and reacted_at
-- The composite key allows one reaction per user per post.
CREATE TABLE reacts (
    user_id INTEGER NOT NULL REFERENCES users(user_id),
    post_id INTEGER NOT NULL REFERENCES post(post_id),
    type TEXT NOT NULL,
    reacted_at TEXT NOT NULL DEFAULT (datetime('now'))
               CHECK (datetime(reacted_at) IS NOT NULL),
    PRIMARY KEY (user_id, post_id)
);