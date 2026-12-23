from datetime import UTC, datetime, timedelta

from deadline_bot.models import Deadline, Priority
from deadline_bot.scheduler import send_due_reminders
from tests.fakes import Outbox

DUE = datetime(2026, 12, 25, 20, 59, tzinfo=UTC)


async def add(storage, title: str = "Курсовая", due_at: datetime = DUE) -> Deadline:
    return await storage.add_deadline(Deadline(user_id=1, title=title, due_at=due_at))


async def test_sends_each_reminder_once(storage):
    await add(storage)
    outbox = Outbox()
    now = DUE - timedelta(days=2)

    assert await send_due_reminders(storage, outbox, now) == 1
    assert await send_due_reminders(storage, outbox, now + timedelta(minutes=1)) == 0
    assert outbox.messages[0][0] == 1
    assert "через 3 дня" in outbox.messages[0][1]


async def test_walks_through_all_offsets(storage):
    await add(storage)
    outbox = Outbox()
    for before in (timedelta(days=3), timedelta(days=1), timedelta(hours=3), timedelta(hours=1)):
        await send_due_reminders(storage, outbox, DUE - before)
    assert len(outbox.messages) == 3


async def test_nothing_before_first_offset(storage):
    await add(storage)
    outbox = Outbox()
    assert await send_due_reminders(storage, outbox, DUE - timedelta(days=5)) == 0


async def test_failed_send_is_retried_next_tick(storage):
    await add(storage)
    now = DUE - timedelta(hours=2)

    assert await send_due_reminders(storage, Outbox(fail=True), now) == 0
    outbox = Outbox()
    assert await send_due_reminders(storage, outbox, now + timedelta(minutes=1)) == 1


async def test_high_priority_gets_four_reminders(storage):
    await storage.add_deadline(
        Deadline(user_id=1, title="Экзамен", due_at=DUE, priority=Priority.HIGH)
    )
    outbox = Outbox()
    for hours in (72, 24, 6, 3):
        await send_due_reminders(storage, outbox, DUE - timedelta(hours=hours))
    assert len(outbox.messages) == 4
