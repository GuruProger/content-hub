import asyncio
import random
from typing import List

from faker import Faker
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_utils import hash_password
from core.models import (
    Article,
    ArticleTag,
    Comment,
    LikeArticle,
    LikeComment,
    Tag,
    User,
    db_helper,
)
from core.models.user import AccountStatus

# Initialize Faker for generating realistic data
fake = Faker()
# Generation settings
NUM_USERS = 20
NUM_ARTICLES_PER_USER = (0, 5)  # Range of articles per user
NUM_COMMENTS_PER_ARTICLE = (0, 10)  # Range of comments per article
LIKE_PROBABILITY = 0.7  # Probability of liking an article/comment
TAG_POOL = [
    "python",
    "fastapi",
    "sqlalchemy",
    "async",
    "backend",
    "frontend",
    "javascript",
    "react",
    "vue",
    "database",
    "docker",
    "kubernetes",
    "devops",
    "testing",
    "ai",
    "ml",
    "datascience",
    "web",
    "mobile",
    "security",
]
MAX_TAGS_PER_ARTICLE = 5


def _fake_identity(index: int) -> tuple[str, str]:
    username = f"fake_user_{index}"
    return username, f"{username}@example.com"


async def create_fake_tags(session: AsyncSession) -> List[Tag]:
    """Ensure all pool tags exist and return the complete tag list."""
    result = await session.execute(select(Tag).where(Tag.name.in_(TAG_POOL)))
    existing_by_name = {tag.name: tag for tag in result.scalars().all()}

    tags: list[Tag] = []
    new_tags: list[Tag] = []
    for tag_name in TAG_POOL:
        tag = existing_by_name.get(tag_name)
        if tag is None:
            tag = Tag(name=tag_name)
            session.add(tag)
            existing_by_name[tag_name] = tag
            new_tags.append(tag)
        tags.append(tag)

    if new_tags:
        await session.commit()
        for tag in new_tags:
            await session.refresh(tag)
    return tags


async def create_fake_users(session: AsyncSession) -> List[User]:
    """Create or reuse deterministic fake users."""
    identities = [_fake_identity(index) for index in range(1, NUM_USERS + 1)]
    usernames = [username for username, _ in identities]
    emails = [email for _, email in identities]

    result = await session.execute(
        select(User).where(
            or_(User.username.in_(usernames), User.email.in_(emails))
        )
    )
    existing = result.scalars().all()
    by_username = {user.username: user for user in existing}
    by_email = {user.email: user for user in existing}

    users: list[User] = []
    new_users: list[User] = []
    for username, email in identities:
        user = by_username.get(username) or by_email.get(email)
        if user is None:
            user = User(
                username=username,
                email=email,
                password=hash_password(
                    fake.password(length=12, special_chars=False)
                ),
                bio=fake.text(max_nb_chars=200) if random.random() > 0.3 else None,
                status=random.choice(list(AccountStatus)),
                created_at=fake.date_time_between(start_date="-1y"),
                is_admin=random.random() < 0.1,
                rating=random.randint(0, 100),
                avatar=None,
            )
            session.add(user)
            new_users.append(user)
            by_username[username] = user
            by_email[email] = user
        users.append(user)

    if new_users:
        await session.commit()
        for user in new_users:
            await session.refresh(user)
    return users


async def create_fake_articles(
    session: AsyncSession, users: List[User], tags: List[Tag]
) -> List[Article]:
    """Create fake articles for users, always linking tags."""
    if not tags:
        tags = await create_fake_tags(session)

    articles = []
    for user in users:
        num_articles = random.randint(*NUM_ARTICLES_PER_USER)
        for _ in range(num_articles):
            article = Article(
                title=fake.sentence(nb_words=6),
                content=fake.text(max_nb_chars=2000),
                user_id=user.id,
                is_published=random.choice([True, False]),
                rating=random.uniform(0, 5),
                created_at=fake.date_time_between(start_date=user.created_at),
            )
            session.add(article)
            await session.flush()  # Get article ID before creating relationships

            articles.append(article)

            num_tags = random.randint(1, min(MAX_TAGS_PER_ARTICLE, len(tags)))
            selected_tags = random.sample(tags, k=num_tags)
            for tag in selected_tags:
                article_tag = ArticleTag(article_id=article.id, tag_id=tag.id)
                session.add(article_tag)

    await session.commit()
    return articles


async def create_fake_comments(
    session: AsyncSession, users: List[User], articles: List[Article]
) -> List[Comment]:
    """Creates fake comments for articles"""
    comments = []
    for article in articles:
        num_comments = random.randint(*NUM_COMMENTS_PER_ARTICLE)
        for _ in range(num_comments):
            commenter = random.choice(users)
            comment = Comment(
                content=fake.text(max_nb_chars=300),
                article_id=article.id,
                user_id=commenter.id,
                created_at=fake.date_time_between(start_date=article.created_at),
            )
            session.add(comment)
            comments.append(comment)

    await session.commit()
    return comments


async def create_fake_likes(
    session: AsyncSession,
    users: List[User],
    articles: List[Article],
    comments: List[Comment],
):
    """Creates fake likes for articles and comments"""
    # Article likes
    for article in articles:
        for user in users:
            if random.random() < LIKE_PROBABILITY and user.id != article.user_id:
                like = LikeArticle(
                    article_id=article.id,
                    user_id=user.id,
                    created_at=fake.date_time_between(start_date=article.created_at),
                )
                session.add(like)

    # Comment likes
    for comment in comments:
        for user in users:
            if user.id != comment.user_id and random.random() < LIKE_PROBABILITY:
                like = LikeComment(
                    comment_id=comment.id,
                    user_id=user.id,
                    created_at=fake.date_time_between(start_date=comment.created_at),
                )
                session.add(like)

    await session.commit()


async def main():
    print("Starting data generation...")

    async with db_helper.session_factory() as session:
        print("Ensuring tags...")
        tags = await create_fake_tags(session)
        print(f"Ensured {len(tags)} tags")

        print("Creating or reusing users...")
        users = await create_fake_users(session)
        print(f"Ensured {len(users)} users")

        print("Creating articles with tags...")
        articles = await create_fake_articles(session, users, tags)
        print(f"Created {len(articles)} articles")

        print("Creating comments...")
        comments = await create_fake_comments(session, users, articles)
        print(f"Created {len(comments)} comments")

        print("Creating likes...")
        await create_fake_likes(session, users, articles, comments)
        print("Created likes")

        print("Data generation completed successfully!")


if __name__ == "__main__":
    asyncio.run(main())
