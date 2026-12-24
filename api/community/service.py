from datetime import datetime
import hashlib
import io
import json
import logging
from typing import Optional
from uuid import uuid4

from fastapi import File, HTTPException, UploadFile
from util.object_storage import create_object_storage_client
from PIL import Image, UnidentifiedImageError
from slugify import slugify
from sqlalchemy import text

from api.community.community_function import CommunityFunction
from api.community.community_req_models import CreateCommunity, FollowUser, ReqPostReport
from api.community.community_res_models import (
    CommunityPosts,
    CommunityPostsView,
    PostReport,
)
from api.community.inline_images import IMAGE_MAX_BYTES, IMAGE_MAX_PIXELS, InlineImageTooLarge, replace_images
from api.community.util import CommunityUtil
from api.user.permission import require_admin, require_not_restricted
from api.user.public_identity import email_of, hide_emails
from database import Database
from dotenv import load_dotenv
from util.kafka_producer import notify_after_commit
from util.rate_limit import consume_limit
from util.snowflake_id import SnowflakeGenerator

from util.http_exceptions import HttpError

logger = logging.getLogger("api.community")

load_dotenv()
snowflake = SnowflakeGenerator(datacenter_id=1, worker_id=1)
bucket_name = "eftlibrary"
folder_name = "tkl_community/posts_image"
Image.init()
# AVIF support depends on the installed Pillow build.
image_formats = tuple(name for name in ("JPEG", "PNG", "WEBP", "GIF", "BMP", "AVIF") if name in Image.OPEN)
image_max_bytes = IMAGE_MAX_BYTES
image_max_pixels = IMAGE_MAX_PIXELS
image_daily_limit = 100

object_storage_client = create_object_storage_client()


class CommunityService:
    @staticmethod
    def upload_image(user_email: str, file: UploadFile = File(...)):
        if file.size is None or file.size > image_max_bytes:
            raise HttpError.IMAGE_TOO_LARGE.exception()
        # The key holds a digest, not the address.
        consume_limit("community-image", hashlib.sha256(user_email.encode()).hexdigest(), image_daily_limit, 86400)
        timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S%f")
        object_name = f"{folder_name}/{timestamp}_{uuid4().hex}.webp"
        try:
            # Reads the header only; the pixels are decoded after the size check.
            image = Image.open(file.file, formats=image_formats)
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
            raise HttpError.UNSUPPORTED_IMAGE.exception() from None
        if image.width * image.height > image_max_pixels:
            raise HttpError.IMAGE_TOO_LARGE.exception()
        try:
            image.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            image.save(buffer, format="WEBP", quality=90, method=6)
            buffer.seek(0)
            object_storage_client.put_object(
                bucket_name,
                object_name,
                data=buffer,
                length=buffer.getbuffer().nbytes,
                content_type="image/webp",
            )
        except Exception as e:
            # Storage and decoder messages can contain internal addresses.
            logger.error("upload_image_v3 failed: %s", type(e).__name__)
            raise HttpError.IMAGE_PROCESSING_FAILED.exception() from None

        return {"image_url": f"https://image.eftlibrary.com/{bucket_name}/{object_name}"}

    @staticmethod
    def _store_inline_images(contents: Optional[str]):
        try:
            return replace_images(contents, object_storage_client, reject_oversized=True)[0] if contents else contents
        except InlineImageTooLarge:
            raise HttpError.IMAGE_TOO_LARGE.exception() from None
        except Exception:
            # Saving the post matters more than moving its pictures.
            logger.warning("inline images were kept in the post")
            return contents

    @staticmethod
    def create_posts(post_info: CreateCommunity, user_email: str):
        try:
            new_id = snowflake.generate_id()
            slug = slugify(post_info.title)
            with Database.SessionLocal() as s:
                require_not_restricted(s, user_email)
                contents = CommunityService._store_inline_images(post_info.contents)
                thumbnail = CommunityFunction.extract_thumbnail_img(contents)
                s.add(
                    CommunityPosts(
                        id=new_id,
                        slug=slug,
                        user_email=user_email,
                        category=post_info.category,
                        title=post_info.title,
                        contents=contents,
                        thumbnail=thumbnail,
                        delete_by_user=False,
                        delete_by_admin=False,
                        create_time=datetime.now(),
                        update_time=datetime.now(),
                    )
                )
                s.add(CommunityPostsView(post_id=new_id, view_count=1))
                s.commit()

            notify_after_commit(
                json.dumps(
                    {
                        "url": f"{new_id}-{slug}",
                        "title": post_info.title,
                        "author_email": user_email,
                        "author_nickname": post_info.nickname,
                        "noti_type": "create_post",
                    }
                )
            )
            return {"url": f"{new_id}-{slug}"}
        except HTTPException:
            raise
        except Exception as e:
            logger.error(
                f"create_posts_v3 error: {e}",
                exc_info=True,
            )
            return None

    @staticmethod
    def get_posts(
        category: str, page_num: int, user_email: Optional[str] = None, *, preview: bool = True
    ):
        try:
            limit, offset = 20, (page_num - 1) * 20
            with Database.SessionLocal() as s:
                if category == "issue":
                    posts_sql = text(CommunityUtil.get_posts_with_issue(preview=preview))
                    count_sql = text(CommunityUtil.get_post_issue_count())
                elif category == "all":
                    posts_sql = text(CommunityUtil.get_posts_with_all(preview=preview))
                    count_sql = text(CommunityUtil.get_post_all_count())
                else:
                    posts_sql = text(CommunityUtil.get_posts_with_category(preview=preview))
                    count_sql = text(CommunityUtil.get_post_category_count())
                params = {
                    "limit": limit,
                    "offset": offset,
                    "category": category,
                    "user_email": user_email,
                }
                posts = [dict(row) for row in s.execute(posts_sql, params).mappings()]
                total = s.execute(count_sql, params).scalar() or 0
                return {
                    "total": total,
                    "max_page_count": (total + limit - 1) // limit,
                    "posts": hide_emails(s, posts),
                }
        except Exception as e:
            logger.error(f"get_posts_v3 error: {e}", exc_info=True)
            return None

    @staticmethod
    def get_detail_post(
        post_id_slug: str, user_email: str, page_category: str, *, compact: bool = False
    ):
        try:
            with Database.SessionLocal() as s:
                post_id = CommunityFunction.parse_id_and_slug(post_id_slug)
                post = CommunityFunction.fetch_post_detail(s, post_id, user_email)
                if post is None:
                    return None
                author = CommunityFunction.fetch_author_meta(s, post_id, user_email)
                if compact:
                    links = s.execute(
                        text(CommunityUtil.get_related_post_links()),
                        {"category": post["category"], "user_email": user_email},
                    )
                    return hide_emails(s, {
                        "post_detail": post,
                        "author_detail": author,
                        "related_posts": [dict(row) for row in links.mappings()],
                    })
                return hide_emails(s, {
                    "post_detail": post,
                    "author_detail": author,
                    "posts": CommunityFunction.fetch_posts_with_paging(
                        s, post_id, page_category, user_email
                    ),
                })
        except Exception as e:
            logger.error(
                f"get_detail_post_v3: {post_id_slug}, {page_category}, error: {e}",
                exc_info=True,
            )
            return None

    @staticmethod
    def get_side_info(user_email: Optional[str], *, preview: bool = True):
        try:
            with Database.SessionLocal() as s:
                issue_posts = s.execute(
                    text(CommunityUtil.get_posts_with_issue(preview=preview)),
                    {"limit": 5, "offset": 0, "user_email": user_email},
                )
                return {
                    "issue_posts": hide_emails(s, [dict(row) for row in issue_posts.mappings()]),
                    "notice_posts": CommunityFunction.fetch_notice_posts(s),
                }
        except Exception as e:
            logger.error(f"get_side_info_v3 error: {e}", exc_info=True)
            return None

    @staticmethod
    def get_detail_post_meta_data(post_id_slug: str, user_email: str):
        try:
            with Database.SessionLocal() as s:
                post_id = CommunityFunction.parse_id_and_slug(post_id_slug)
                result = s.execute(
                    text(CommunityUtil.get_post_detail_meta_data()),
                    {"post_id": post_id, "user_email": user_email},
                )
                return [dict(row) for row in result.mappings()][0]
        except Exception as e:
            logger.error(
                f"get_detail_post_meta_data_v3: {post_id_slug}, error: {e}",
                exc_info=True,
            )
            return None

    @staticmethod
    def like_post(post_id: str, user_email: str):
        return CommunityService._toggle_post_reaction(int(post_id), user_email, 1)

    @staticmethod
    def dislike_post(post_id: str, user_email: str):
        return CommunityService._toggle_post_reaction(int(post_id), user_email, 0)

    @staticmethod
    def _toggle_post_reaction(post_id: int, user_email: str, next_value: int):
        try:
            with Database.SessionLocal() as s:
                result = s.execute(
                    text(
                        """
                        INSERT INTO community_posts_reactions
                            (post_id, user_email, reaction_type, update_time)
                        VALUES
                            (:post_id, :user_email, :next_value, :update_time)
                        ON CONFLICT (post_id, user_email) DO UPDATE
                        SET reaction_type = CASE
                                WHEN :next_value = 1 THEN
                                    CASE
                                        WHEN COALESCE(community_posts_reactions.reaction_type, -1) IN (0, -1)
                                        THEN 1
                                        ELSE -1
                                    END
                                ELSE
                                    CASE
                                        WHEN COALESCE(community_posts_reactions.reaction_type, -1) IN (1, -1)
                                        THEN 0
                                        ELSE -1
                                    END
                            END,
                            update_time = excluded.update_time
                        RETURNING reaction_type;
                        """
                    ),
                    {
                        "post_id": post_id,
                        "user_email": user_email,
                        "next_value": next_value,
                        "update_time": datetime.now(),
                    },
                )
                reaction_type = result.scalar_one()
                s.commit()
                return {"result": reaction_type}
        except Exception as e:
            logger.error(f"toggle_post_reaction_v3: {post_id}, error: {e}", exc_info=True)
            return None

    @staticmethod
    def bookmark_post(post_id: str, user_email: str):
        try:
            with Database.SessionLocal() as s:
                bigint_post_id = int(post_id)
                deleted = s.execute(
                    text(
                        """
                        DELETE FROM community_posts_bookmark
                        WHERE email = :email AND post_id = :post_id
                        RETURNING 1;
                        """
                    ),
                    {"email": user_email, "post_id": bigint_post_id},
                )
                if deleted.scalar() is None:
                    s.execute(
                        text(
                            """
                            INSERT INTO community_posts_bookmark
                                (email, post_id, create_time)
                            VALUES
                                (:email, :post_id, :create_time)
                            ON CONFLICT (email, post_id) DO NOTHING;
                            """
                        ),
                        {
                            "email": user_email,
                            "post_id": bigint_post_id,
                            "create_time": datetime.now(),
                        },
                    )
                s.commit()
                return {"result": 1}
        except Exception as e:
            logger.error(f"bookmark_post_v3: {post_id}, error: {e}", exc_info=True)
            return None

    @staticmethod
    def toggle_follow(request_info: FollowUser, user_email: str):
        try:
            with Database.SessionLocal() as s:
                notify_follow = False
                target_email = email_of(s, request_info.following_id)
                deleted = s.execute(
                    text(
                        """
                        DELETE FROM user_follows
                        WHERE follower_email = :follower_email
                          AND following_email = :following_email
                        RETURNING 1;
                        """
                    ),
                    {
                        "follower_email": target_email,
                        "following_email": user_email,
                    },
                )
                if deleted.scalar() is None:
                    inserted = s.execute(
                        text(
                            """
                            INSERT INTO user_follows
                                (follower_email, following_email, create_time)
                            VALUES
                                (:follower_email, :following_email, :create_time)
                            ON CONFLICT (follower_email, following_email) DO NOTHING
                            RETURNING 1;
                            """
                        ),
                        {
                            "follower_email": target_email,
                            "following_email": user_email,
                            "create_time": datetime.now(),
                        },
                    )
                    notify_follow = (
                        inserted.scalar() is not None
                        and target_email != user_email
                    )
                s.commit()

            if notify_follow:
                notify_after_commit(
                    json.dumps(
                        {
                            "follower_email": target_email,
                            "following_email": user_email,
                            "author_nickname": request_info.nickname,
                            "noti_type": "follow_user",
                        }
                    )
                )
            return {"result": 1}
        except HTTPException:
            raise
        except Exception as e:
            logger.error(
                f"toggle_follow_v3: {request_info.model_dump()}, error: {e}",
                exc_info=True,
            )
            return None

    @staticmethod
    def check_user_following(following_id: str, user_email: str):
        try:
            with Database.SessionLocal() as s:
                result = s.execute(
                    text(CommunityUtil.check_follow()),
                    {"author_email": email_of(s, following_id), "user_email": user_email},
                )
                return [dict(row) for row in result.mappings()][0]
        except HTTPException:
            raise
        except Exception as e:
            logger.error(
                f"check_user_following_v3 error: {e}",
                exc_info=True,
            )
            return None

    @staticmethod
    def update_post(
        post_id: str,
        slug: str,
        page_category: str,
        title: str,
        contents: str,
        user_email: str,
    ):
        new_slug = slugify(title)
        try:
            with Database.SessionLocal() as s:
                require_not_restricted(s, user_email)
                post = s.query(CommunityPosts).filter(CommunityPosts.id == int(post_id)).first()
                if post and post.user_email == user_email:
                    contents = CommunityService._store_inline_images(contents)
                    thumbnail = CommunityFunction.extract_thumbnail_img(contents)
                    post.update_time = datetime.now()
                    post.title = title
                    post.contents = contents
                    post.thumbnail = thumbnail
                    post.slug = new_slug
                    post.category = page_category
                    s.commit()
                    return {"url": f"{post_id}-{new_slug}"}
                return {"url": f"{post_id}-{slug}"}
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"update_post_v3 error: {e}", exc_info=True)
            return None

    @staticmethod
    def get_update_post_detail(post_id: str, user_email: str):
        try:
            with Database.SessionLocal() as s:
                post = s.query(CommunityPosts).filter(CommunityPosts.id == int(post_id)).first()
                if post and post.user_email == user_email:
                    return {
                        column.name: getattr(post, column.name)
                        for column in CommunityPosts.__table__.columns
                        if column.name != "user_email"
                    } | {"id": str(post.id)}
                return None
        except Exception as e:
            logger.error(
                f"get_update_post_detail_v3: {post_id}, error: {e}",
                exc_info=True,
            )
            return None

    @staticmethod
    def delete_post_by_admin(post_id: str, user_email: str):
        return CommunityService._delete_post(post_id, "admin", user_email)

    @staticmethod
    def delete_post_by_user(post_id: str, user_email: str):
        return CommunityService._delete_post(post_id, "user", user_email)

    @staticmethod
    def _delete_post(post_id: str, delete_type: str, user_email: str):
        try:
            with Database.SessionLocal() as s:
                if delete_type == "admin":
                    require_admin(s, user_email)
                post = s.query(CommunityPosts).filter(CommunityPosts.id == int(post_id)).first()
                if post is None:
                    raise HttpError.POST_NOT_FOUND.exception()
                if delete_type != "admin" and post.user_email != user_email:
                    raise HttpError.POST_OWNER_REQUIRED.exception()
                post.update_time = datetime.now()
                if delete_type == "admin":
                    post.delete_by_admin = True
                else:
                    post.delete_by_user = True
                s.commit()
                return {"result": 1}
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"delete_post_by_{delete_type}_v3: {post_id}, error: {e}", exc_info=True)
            return None

    @staticmethod
    def get_search(
        search_type: str, word: str, page_num: int, user_email: Optional[str] = None,
        *, preview: bool = True,
    ):
        try:
            limit, offset = 20, (page_num - 1) * 20
            params = {
                "limit": limit,
                "offset": offset,
                "word": f"%{word}%",
                "user_email": user_email,
            }
            with Database.SessionLocal() as s:
                search_result = s.execute(
                    text(CommunityFunction.get_search_sql(search_type, preview=preview)),
                    params,
                )
                total = s.execute(
                    text(CommunityFunction.get_search_total_count_sql(search_type)),
                    params,
                ).scalar()
                return {
                    "search_result": hide_emails(s, [dict(row) for row in search_result.mappings()]),
                    "total_count": total,
                    "max_page_count": (total + limit - 1) // limit,
                }
        except Exception as e:
            logger.error(f"get_search_v3 error: {e}", exc_info=True)
            return None

    @staticmethod
    def report_post(request_info: ReqPostReport, user_email: str):
        try:
            with Database.SessionLocal() as s:
                target_email = s.scalar(
                    text("SELECT user_email FROM community_posts WHERE id = :post_id"),
                    {"post_id": int(request_info.post_id)},
                )
                if target_email is None:
                    raise HttpError.POST_NOT_FOUND.exception()
                s.add(
                    PostReport(
                        target_post_id=int(request_info.post_id),
                        request_email=user_email,
                        target_email=target_email,
                        reason_type=request_info.reason_type,
                        reason=request_info.reason,
                        create_time=datetime.now(),
                    )
                )
                s.commit()
                return {"result": 1}
        except HTTPException:
            raise
        except Exception as e:
            logger.error(
                f"report_post_v3: {request_info.model_dump()}, error: {e}",
                exc_info=True,
            )
            return None

    @staticmethod
    def increase_view_count(post_id_slug: str):
        try:
            with Database.SessionLocal() as s:
                post_id = CommunityFunction.parse_id_and_slug(post_id_slug)
                s.execute(text(CommunityUtil.increase_view_count()), {"post_id": post_id})
                s.commit()
                return {"result": 1}
        except Exception as e:
            logger.error(
                f"increase_view_count_v3: {post_id_slug}, error: {e}",
                exc_info=True,
            )
            return None
