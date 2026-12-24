from typing import Optional

from fastapi import APIRouter, Depends
from util.auth import BearerToken

from api.comment.comment_req_models import (
    CommentReaction,
    DeleteComment,
    GetComments,
    InsertChildComment,
    InsertParentComment,
    ReqCommentReport,
    UpdateComment,
)
from api.comment.service import CommentService
from api.constants import Message
from api.response import CustomResponse
from api.user.public_identity import viewer_email
from api.user.util import UserUtil
from util.constants import HTTPCode

router = APIRouter(tags=["Comment"])

oauth2_scheme = BearerToken(tokenUrl="token", auto_error=False)


@router.post("/v3/insert-parent-comment", include_in_schema=False)
def insert_parent_comment(
    request_info: InsertParentComment, token: str = Depends(oauth2_scheme)
):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommentService.insert_parent_comment(request_info, user_email)
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.post("/v3/insert-child-comment", include_in_schema=False)
def insert_child_comment(
    request_info: InsertChildComment, token: str = Depends(oauth2_scheme)
):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommentService.insert_child_comment(request_info, user_email)
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.post("/v3/get-comments")
def get_comments(request_info: GetComments, token: Optional[str] = Depends(oauth2_scheme)):
    result = CommentService.get_comment(
        request_info.post_id,
        request_info.page_num,
        request_info.issue_comment_id,
        viewer_email(token),
    )
    if result is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)


@router.post("/v3/like-comment", include_in_schema=False)
def like_comment(request_info: CommentReaction, token: str = Depends(oauth2_scheme)):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommentService.like_comment(request_info.comment_id, user_email)
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.post("/v3/dislike-comment", include_in_schema=False)
def dislike_comment(
    request_info: CommentReaction, token: str = Depends(oauth2_scheme)
):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommentService.dislike_comment(
            request_info.comment_id, user_email
        )
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.post("/v3/update-comment", include_in_schema=False)
def update_comment(request_info: UpdateComment, token: str = Depends(oauth2_scheme)):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommentService.update_comment(
            request_info.comment_id, request_info.contents, user_email
        )
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.post("/v3/delete-comment-by-admin", include_in_schema=False)
def delete_comment_by_admin(
    request_info: DeleteComment, token: str = Depends(oauth2_scheme)
):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommentService.delete_comment_by_admin(request_info.comment_id, user_email)
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.post("/v3/delete-comment-by-user", include_in_schema=False)
def delete_comment_by_user(
    request_info: DeleteComment, token: str = Depends(oauth2_scheme)
):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommentService.delete_comment_by_user(request_info.comment_id, user_email)
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.post("/v3/report-comment", include_in_schema=False)
def report_comment(
    request_info: ReqCommentReport, token: str = Depends(oauth2_scheme)
):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommentService.report_comment(request_info, user_email)
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
