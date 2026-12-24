from typing import Annotated, Optional

from fastapi import APIRouter, Depends, File, Query, UploadFile
from util.auth import BearerToken

from api.community.community_req_models import (
    CheckFollow,
    CreateCommunity,
    FollowUser,
    GetPostDetail,
    GetUpdatePostDetail,
    PostBookmark,
    PostDelete,
    PostReaction,
    ReqPostReport,
    UpdateCommunity,
)
from api.community.service import CommunityService
from api.constants import Message
from api.response import CustomResponse
from api.user.public_identity import viewer_email
from api.user.util import UserUtil
from util.constants import HTTPCode

from util.http_exceptions import HttpError

router = APIRouter(tags=["Community"])

oauth2_scheme = BearerToken(tokenUrl="token", auto_error=False)


@router.post("/v3/upload-image", include_in_schema=False)
def upload_image(file: UploadFile = File(...), token: str = Depends(oauth2_scheme)):
    user_email = UserUtil.verify_google_token(access_token=token)
    result = CommunityService.upload_image(user_email, file)
    if result is None:
        raise HttpError.IMAGE_PROCESSING_FAILED.exception()
    return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)


@router.post("/v3/create-posts", include_in_schema=False)
def create_posts(post_info: CreateCommunity, token: str = Depends(oauth2_scheme)):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommunityService.create_posts(post_info, user_email)
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.get("/v3/get/{category}")
def get_posts(
    category: str,
    page_num: Annotated[int, Query(ge=1)],
    token: Optional[str] = Depends(oauth2_scheme),
):
    user_email: Optional[str] = None
    if token:
        user_email = UserUtil.verify_google_token(access_token=token)
    result = CommunityService.get_posts(category, page_num, user_email)
    if result is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)


@router.get("/v3/search")
def get_search_posts(
    page_num: Annotated[int, Query(ge=1)],
    word: str,
    search_type: str,
    token: Optional[str] = Depends(oauth2_scheme),
):
    user_email: Optional[str] = None
    if token:
        user_email = UserUtil.verify_google_token(access_token=token)
    result = CommunityService.get_search(search_type, word, page_num, user_email)
    if result is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)


@router.post("/v3/detail")
def get_posts_detail(request_info: GetPostDetail, token: Optional[str] = Depends(oauth2_scheme)):
    result = CommunityService.get_detail_post(
        request_info.url,
        viewer_email(token),
        request_info.page_category,
        compact=request_info.compact,
    )
    if result is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)


@router.get("/v3/side-post")
def get_side_post(token: Optional[str] = Depends(oauth2_scheme)):
    user_email: Optional[str] = None
    if token:
        user_email = UserUtil.verify_google_token(access_token=token)
    result = CommunityService.get_side_info(user_email)
    if result is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)


@router.post("/v3/detail-meta-data")
def get_posts_detail_meta_data(
    request_info: GetPostDetail, token: Optional[str] = Depends(oauth2_scheme)
):
    result = CommunityService.get_detail_post_meta_data(
        request_info.url, viewer_email(token)
    )
    if result is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)


@router.post("/v3/like-post", include_in_schema=False)
def like_post(request_info: PostReaction, token: str = Depends(oauth2_scheme)):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommunityService.like_post(request_info.post_id, user_email)
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.post("/v3/dislike-post", include_in_schema=False)
def dislike_post(request_info: PostReaction, token: str = Depends(oauth2_scheme)):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommunityService.dislike_post(request_info.post_id, user_email)
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.post("/v3/bookmark-post", include_in_schema=False)
def bookmark_post(request_info: PostBookmark, token: str = Depends(oauth2_scheme)):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommunityService.bookmark_post(request_info.post_id, user_email)
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.post("/v3/follow-user", include_in_schema=False)
def follow_user(request_info: FollowUser, token: str = Depends(oauth2_scheme)):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommunityService.toggle_follow(request_info, user_email)
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.post("/v3/check-follow", include_in_schema=False)
def check_follow(request_info: CheckFollow, token: str = Depends(oauth2_scheme)):
    user_email = UserUtil.verify_google_token(access_token=token)
    result = CommunityService.check_user_following(request_info.following_id, user_email)
    if result is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)


@router.post("/v3/update-post", include_in_schema=False)
def update_post(post_info: UpdateCommunity, token: str = Depends(oauth2_scheme)):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommunityService.update_post(
            post_info.id,
            post_info.slug,
            post_info.category,
            post_info.title,
            post_info.contents,
            user_email,
        )
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.post("/v3/get-update-post-detail", include_in_schema=False)
def get_update_post_detail(
    post_info: GetUpdatePostDetail, token: str = Depends(oauth2_scheme)
):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommunityService.get_update_post_detail(
            post_info.post_id, user_email
        )
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.post("/v3/delete-post-by-admin", include_in_schema=False)
def delete_post_by_admin(
    request_info: PostDelete, token: str = Depends(oauth2_scheme)
):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommunityService.delete_post_by_admin(request_info.post_id, user_email)
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.post("/v3/delete-post-by-user", include_in_schema=False)
def delete_post_by_user(
    request_info: PostDelete, token: str = Depends(oauth2_scheme)
):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommunityService.delete_post_by_user(request_info.post_id, user_email)
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.post("/v3/report-post", include_in_schema=False)
def report_post(request_info: ReqPostReport, token: str = Depends(oauth2_scheme)):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = CommunityService.report_post(request_info, user_email)
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)


@router.post("/v3/increase-view-count", include_in_schema=False)
def increase_view_count(request_info: PostReaction):
    result = CommunityService.increase_view_count(request_info.post_id)
    if result is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
