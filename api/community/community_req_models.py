from pydantic import BaseModel


class CreateCommunity(BaseModel):
    title: str | None
    category: str| None
    contents: str| None
    nickname: str| None


class UpdateCommunity(BaseModel):
    title: str
    category: str
    contents: str
    id: str
    slug: str


class ViewCount(BaseModel):
    post_id: str


class PostReaction(BaseModel):
    post_id: str


class PostBookmark(BaseModel):
    post_id: str


class PostDelete(BaseModel):
    post_id: str


class FollowUser(BaseModel):
    following_id: str
    nickname: str


class CheckFollow(BaseModel):
    following_id: str


class GetUpdatePostDetail(BaseModel):
    post_id: str


class GetPostDetail(BaseModel):
    url: str
    page_category: str
    compact: bool = False


class ReqPostReport(BaseModel):
    post_id: str
    reason_type: str
    reason: str
