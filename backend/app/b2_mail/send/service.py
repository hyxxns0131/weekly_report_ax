"""B2-05·08 발송 뒤 보관 순서.

발송(send.py)이 성공한 뒤에만 드라이브 보관(archive.py)을 한다.
보관이 실패해도 발송 기록('발송함')은 그대로 두고, 실패 사유는 보관 기록에만 남긴다.
화면은 보관 기록을 읽어 "보관 실패 · [드라이브에 다시 보관]"을 보여 준다.
"""

from app.b2_mail.send import archive, send
from app.core.schema import MailDraft
from app.core.storage import repo


def send_then_archive(d: MailDraft, user: str) -> str | None:
    """보내고 보관한다. 보관 실패 사유를 돌려주고, 성공하면 None. 발송이 막히면 SendRejected."""
    send.send(d)
    sent = repo.get_draft(d.id)
    if sent is None:  # 보낸 직전에 지워진 경우: 보관할 것이 없다
        return "보낸 초안을 다시 읽지 못해 보관하지 못했습니다."
    try:
        archive.archive_draft(sent, user)
    except archive.ArchiveError as e:
        return str(e)
    return None
