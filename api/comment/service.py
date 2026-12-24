from datetime import datetime
import json
import logging

from fastapi import HTTPException
from nanoid import generate
from sqlalchemy import text

from api.comment.comment_req_models import (
    InsertChildComment,
    InsertParentComment,
    ReqCommentReport,
)
from api.comment.comment_res_models import CommentReport
from api.comment.util import CommentUtil
from api.user.permission import require_admin, require_not_restricted
from api.user.public_identity import hide_emails
from database import Database
from util.http_exceptions import HttpError
from util.kafka_producer import notify_after_commit

logger = logging.getLogger("api.comment")


class CommentService:
    @staticmethod
    def insert_parent_comment(request_info: InsertParentComment, user_email: str):
        try:
            with Database.SessionLocal() as s:
                require_not_restricted(s, user_email)
                new_id = generate(size=12)
                bigint_post_id = int(request_info.post_id)
                s.execute(
                    text(CommentUtil.insert_parent_comment()),
                    {
                        "comment_id": new_id,
                        "post_id": bigint_post_id,
                        "contents": request_info.contents,
                        "user_email": user_email,
                    },
                )
                author_email = s.scalar(
                    text("SELECT user_email FROM community_posts WHERE id = :post_id"),
                    {"post_id": bigint_post_id},
                )
                s.commit()

                if author_email != user_email:
                    notify_after_commit(
                        json.dumps(
                            {
                                "url": f"{bigint_post_id}-{request_info.slug}?comment_id={new_id}",
                                "author_email": user_email,
                                "post_id": bigint_post_id,
                                "author_nickname": request_info.nickname,
                                "title": request_info.title,
                                "noti_type": "create_parent_comment",
                            }
                        )
                    )

                return {"result": 1}
        except HTTPException:
            raise
        except Exception as e:
            logger.error(
                f"insert_parent_comment_v3: {request_info.model_dump()}, error: {e}",
                exc_info=True,
            )
            return None

    @staticmethod
    def insert_child_comment(request_info: InsertChildComment, user_email: str):
        try:
            with Database.SessionLocal() as s:
                require_not_restricted(s, user_email)
                new_id = generate(size=12)
                bigint_post_id = int(request_info.post_id)
                s.execute(
                    text(CommentUtil.insert_child_comment()),
                    {
                        "comment_id": new_id,
                        "parent_comment_id": request_info.parent_comment_id,
                        "post_id": bigint_post_id,
                        "contents": request_info.contents,
                        "user_email": user_email,
                    },
                )
                author_email = s.scalar(
                    text("SELECT user_email FROM community_posts WHERE id = :post_id"),
                    {"post_id": bigint_post_id},
                )
                s.commit()

                if author_email != user_email:
                    notify_after_commit(
                        json.dumps(
                            {
                                "url": f"{bigint_post_id}-{request_info.slug}?comment_id={new_id}",
                                "author_email": user_email,
                                "post_id": bigint_post_id,
                                "parent_comment_id": request_info.parent_comment_id,
                                "author_nickname": request_info.nickname,
                                "title": request_info.title,
                                "noti_type": "create_child_comment",
                            }
                        )
                    )

                return {"result": 1}
        except HTTPException:
            raise
        except Exception as e:
            logger.error(
                f"insert_child_comment_v3: {request_info.model_dump()}, error: {e}",
                exc_info=True,
            )
            return None

    @staticmethod
    def get_comment(
        post_id: str, page_num: int, issue_comment_id: str, user_email: str
    ):
        try:
            limit = 20
            with Database.SessionLocal() as s:
                bigint_post_id = int(post_id)
                total = s.execute(
                    text(CommentUtil.get_comment_total_count()),
                    {"post_id": bigint_post_id},
                ).scalar()
                max_page_count = (total + limit - 1) // limit

                if issue_comment_id:
                    current_page_num = s.execute(
                        text(CommentUtil.get_issue_comment_page()),
                        {
                            "post_id": bigint_post_id,
                            "comment_id": issue_comment_id,
                            "limit": limit,
                        },
                    ).scalar()
                elif page_num == 0:
                    current_page_num = max_page_count
                else:
                    current_page_num = page_num

                rn_start = (current_page_num - 1) * limit + 1
                rn_end = current_page_num * limit

                comments = s.execute(
                    text(CommentUtil.get_comment()),
                    {
                        "post_id": bigint_post_id,
                        "user_email": user_email,
                        "rn_start": rn_start,
                        "rn_end": rn_end,
                    },
                )
                issue_comments = s.execute(
                    text(CommentUtil.get_issue_comment()),
                    {"post_id": bigint_post_id},
                )

                return {
                    "comments": hide_emails(s, [dict(row) for row in comments.mappings()]),
                    "issue_comments": hide_emails(s, [dict(row) for row in issue_comments.mappings()]),
                    "total": total,
                    "max_page_count": max_page_count,
                    "current_page_num": current_page_num,
                }
        except Exception as e:
            logger.error(f"get_comment_v3 error: {e}", exc_info=True)
            return None

    @staticmethod
    def update_comment(comment_id: str, contents: str, user_email: str):
        try:
            with Database.SessionLocal() as s:
                require_not_restricted(s, user_email)
                updated = s.execute(
                    text(CommentUtil.update_comment()),
                    {
                        "comment_id": comment_id,
                        "contents": contents,
                        "user_email": user_email,
                        "update_time": datetime.now(),
                    },
                )
                CommentService._require_changed(s, updated, comment_id)
                s.commit()
                return {"result": 1}
        except HTTPException:
            raise
        except Exception as e:
            logger.error(
                f"update_comment_v3: {comment_id}, {contents}, error: {e}",
                exc_info=True,
            )
            return None

    @staticmethod
    def delete_comment_by_user(comment_id: str, user_email: str):
        return CommentService._delete_comment(
            comment_id, CommentUtil.delete_comment_by_user(), "user", user_email
        )

    @staticmethod
    def delete_comment_by_admin(comment_id: str, user_email: str):
        return CommentService._delete_comment(
            comment_id, CommentUtil.delete_comment_by_admin(), "admin", user_email
        )

    @staticmethod
    def _require_changed(session, result, comment_id: str):
        """The UPDATE is limited to the caller's own row; explain why nothing changed."""
        if result.rowcount:
            return
        exists = session.scalar(
            text("SELECT 1 FROM community_comments WHERE id = :comment_id"),
            {"comment_id": comment_id},
        )
        if exists is None:
            raise HttpError.COMMENT_NOT_FOUND.exception()
        raise HttpError.COMMENT_OWNER_REQUIRED.exception()

    @staticmethod
    def _delete_comment(comment_id: str, sql: str, delete_type: str, user_email: str):
        try:
            with Database.SessionLocal() as s:
                params = {"comment_id": comment_id, "update_time": datetime.now()}
                if delete_type == "admin":
                    require_admin(s, user_email)
                else:
                    params["user_email"] = user_email
                deleted = s.execute(text(sql), params)
                CommentService._require_changed(s, deleted, comment_id)
                s.commit()
                return {"result": 1}
        except HTTPException:
            raise
        except Exception as e:
            logger.error(
                f"delete_comment_by_{delete_type}_v3: {comment_id}, error: {e}",
                exc_info=True,
            )
            return None

    @staticmethod
    def like_comment(comment_id: str, user_email: str):
        return CommentService._toggle_reaction(comment_id, user_email, 1)

    @staticmethod
    def dislike_comment(comment_id: str, user_email: str):
        return CommentService._toggle_reaction(comment_id, user_email, 0)

    @staticmethod
    def _toggle_reaction(comment_id: str, user_email: str, next_value: int):
        try:
            with Database.SessionLocal() as s:
                result = s.execute(
                    text(
                        """
                        INSERT INTO community_comments_reactions
                            (comment_id, email, reaction_type, reaction_time)
                        VALUES
                            (:comment_id, :email, :next_value, :reaction_time)
                        ON CONFLICT (comment_id, email) DO UPDATE
                        SET reaction_type = CASE
                                WHEN :next_value = 1 THEN
                                    CASE
                                        WHEN COALESCE(community_comments_reactions.reaction_type, -1) IN (0, -1)
                                        THEN 1
                                        ELSE -1
                                    END
                                ELSE
                                    CASE
                                        WHEN COALESCE(community_comments_reactions.reaction_type, -1) IN (1, -1)
                                        THEN 0
                                        ELSE -1
                                    END
                            END,
                            reaction_time = excluded.reaction_time
                        RETURNING reaction_type;
                        """
                    ),
                    {
                        "comment_id": comment_id,
                        "email": user_email,
                        "next_value": next_value,
                        "reaction_time": datetime.now(),
                    },
                )
                reaction_type = result.scalar_one()
                s.commit()
                return {"result": reaction_type}
        except Exception as e:
            logger.error(
                f"toggle_reaction_v3: {comment_id}, error: {e}",
                exc_info=True,
            )
            return None

    @staticmethod
    def report_comment(request_info: ReqCommentReport, user_email: str):
        try:
            with Database.SessionLocal() as s:
                target_email = s.scalar(
                    text("SELECT user_email FROM community_comments WHERE id = :comment_id"),
                    {"comment_id": request_info.comment_id},
                )
                if target_email is None:
                    raise HttpError.COMMENT_NOT_FOUND.exception()
                s.add(
                    CommentReport(
                        target_comment_id=request_info.comment_id,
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
                f"report_comment_v3: {request_info.model_dump()}, error: {e}",
                exc_info=True,
            )
            return None
