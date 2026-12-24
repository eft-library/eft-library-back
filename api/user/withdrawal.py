"""Erase a member in one transaction.

Personal records are deleted. Lounge posts and comments stay readable for others,
but their author becomes a random value that is not linked to the account.
Everything that references user_info with ON DELETE CASCADE (builds, votes, live
map chat) disappears together with the member row.
"""
from uuid import uuid4

from sqlalchemy import select, text

from api.live_map.party.models import PartyMember, PartyRoom
from api.live_map.party.service import PartyService

DELETE = (
    "DELETE FROM user_roadmap WHERE email = :email",
    "DELETE FROM user_hideout WHERE email = :email",
    "DELETE FROM user_progress_item WHERE email = :email",
    "DELETE FROM user_kord_breach_preset_modifier WHERE email = :email",
    "DELETE FROM user_kord_breach_preset WHERE email = :email",
    "DELETE FROM user_location_request WHERE email = :email",
    "DELETE FROM where_am_i_raid_state_events WHERE email = :email",
    "DELETE FROM user_notifications WHERE email = :email",
    "DELETE FROM user_follows WHERE :email IN (follower_email, following_email)",
    "DELETE FROM user_block WHERE :email IN (request_email, target_email)",
    "DELETE FROM community_posts_bookmark WHERE email = :email",
    # An active penalty stays until it ends, so rejoining does not lift it.
    "DELETE FROM user_penalty WHERE email = :email AND end_time <= now()",
)

DETACH = (
    "UPDATE community_posts SET user_email = :withdrawn WHERE user_email = :email",
    "UPDATE community_posts_reactions SET user_email = :withdrawn WHERE user_email = :email",
    "UPDATE community_comments SET user_email = :withdrawn WHERE user_email = :email",
    "UPDATE community_comments_reactions SET email = :withdrawn WHERE email = :email",
    *(f"UPDATE {table} SET {column} = :withdrawn WHERE {column} = :email"
      for table in ("user_report", "comment_report", "post_report")
      for column in ("request_email", "target_email")),
    # Notifications already delivered to other members.
    """UPDATE user_notifications
       SET payload = payload - 'author_email' - 'follower_email' - 'following_email'
       WHERE :email IN (payload->>'author_email', payload->>'follower_email', payload->>'following_email')""",
)


def _leave_parties(session, email: str) -> None:
    open_rooms = session.scalars(
        select(PartyMember.room_id).join(PartyRoom, PartyRoom.id == PartyMember.room_id).where(
            PartyMember.user_email == email, PartyMember.status == "joined", PartyRoom.closed_at.is_(None))
    ).all()
    for room_id in open_rooms:
        # Hands the room to the next member, or closes it when nobody is left.
        PartyService(session).leave_room(room_id, email)
    session.flush()
    session.execute(text("""
        DELETE FROM live_map_party_markers m USING live_map_party_members p
        WHERE p.user_email = :email AND m.room_id = p.room_id AND m.created_by_member_id = p.id
    """), {"email": email})
    session.execute(text("DELETE FROM live_map_party_members WHERE user_email = :email"), {"email": email})


def erase_member(session, email: str) -> None:
    _leave_parties(session, email)
    for statement in DELETE:
        session.execute(text(statement), {"email": email})
    params = {"email": email, "withdrawn": f"withdrawn:{uuid4()}"}
    for statement in DETACH:
        session.execute(text(statement), params)
    session.execute(text("DELETE FROM user_info WHERE email = :email"), {"email": email})
