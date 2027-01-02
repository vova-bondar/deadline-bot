import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from io import BytesIO

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    ErrorEvent,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from deadline_bot.commands import (
    ADD_USAGE,
    CommandError,
    parse_add,
    parse_edit,
    parse_id,
    parse_morning,
    parse_offsets,
    parse_timezone,
)
from deadline_bot.config import Settings
from deadline_bot.export import export_calendar
from deadline_bot.formatting import format_deadline, format_list
from deadline_bot.ical import CalendarError
from deadline_bot.importer import (
    Fetch,
    import_calendar,
    normalize_url,
    split_import_args,
    sync_subscription,
)
from deadline_bot.models import Deadline, DeadlineStats, User
from deadline_bot.reminders import ALL_OFFSETS, OFFSET_LABELS
from deadline_bot.storage import Storage

Clock = Callable[[], datetime]

router = Router()

log = logging.getLogger(__name__)


class DeadlineAction(CallbackData, prefix="deadline"):
    action: str
    deadline_id: int


def deadline_keyboard(deadline_id: int) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(
            text=text, callback_data=DeadlineAction(action=action, deadline_id=deadline_id).pack()
        )
        for text, action in (("Готово", "done"), ("Удалить", "delete"))
    ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons])


HELP_TEXT = (
    "Я слежу за учебными дедлайнами и напоминаю о них заранее.\n\n"
    "/add — добавить дедлайн\n"
    "/list — ближайшие дедлайны\n"
    "/week — что сдавать на этой неделе\n"
    "/done 3 — отметить дедлайн №3 сданным\n"
    "/delete 3 — удалить дедлайн №3\n"
    "/edit 3 срок пт 18:00 — перенести срок\n"
    "/morning 8:30 — время утренней сводки, /morning выкл — отключить\n"
    "/stats — сколько сдано вовремя за месяц\n"
    "/export — выгрузить дедлайны в календарь (.ics)\n"
    "/settings — мои настройки, /timezone Новосибирск — сменить часовой пояс\n"
    "/mute 3д и /unmute 3д — выключить и включить напоминание (3д, 1д, 6ч, 3ч)\n"
    "/import ссылка — загрузить календарь .ics, файл можно просто прислать в чат\n"
    "/subscribe ссылка — следить за календарём, обновляю раз в 6 часов\n"
    "Добавь «дедлайны» после ссылки, чтобы брать только сдачи, экзамены и контрольные\n"
    "/subscriptions — мои подписки, /unsubscribe 1 — отписаться\n"
    "/help — эта подсказка\n\n" + ADD_USAGE
)


async def ensure_user(db: Storage, chat_id: int, settings: Settings) -> User:
    user = await db.get_user(chat_id)
    if user is None:
        user = User(chat_id=chat_id, timezone=settings.tz)
        await db.save_user(user)
    return user


@router.message(CommandStart())
async def start(message: Message, db: Storage, settings: Settings) -> None:
    await ensure_user(db, message.chat.id, settings)
    await message.answer("Привет! " + HELP_TEXT)


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    await message.answer(HELP_TEXT)


@router.message(Command("add"))
async def add(
    message: Message, command: CommandObject, db: Storage, settings: Settings, clock: Clock
) -> None:
    user = await ensure_user(db, message.chat.id, settings)
    now = clock().astimezone(user.tz)
    try:
        parsed = parse_add(command.args or "", now)
    except CommandError as error:
        await message.answer(str(error))
        return

    deadline = await db.add_deadline(
        Deadline(
            user_id=user.chat_id,
            title=parsed.title,
            due_at=parsed.due_at,
            priority=parsed.priority,
            course=parsed.course,
        )
    )
    await message.answer(
        "Записал:\n" + format_deadline(deadline, user.tz, now),
        reply_markup=deadline_keyboard(deadline.id),
    )


@router.message(Command("list"))
async def list_command(message: Message, db: Storage, settings: Settings, clock: Clock) -> None:
    user = await ensure_user(db, message.chat.id, settings)
    now = clock()
    overdue = await db.overdue(user.chat_id, now)
    upcoming = await db.upcoming(user.chat_id, now)

    parts = [format_list("Ближайшие дедлайны", upcoming, user.tz, now)]
    if overdue:
        parts.append(format_list("Просрочено", overdue, user.tz, now))
    await message.answer("\n\n".join(parts))


@router.message(Command("week"))
async def week(message: Message, db: Storage, settings: Settings, clock: Clock) -> None:
    user = await ensure_user(db, message.chat.id, settings)
    now = clock()
    deadlines = await db.week_ahead(user.chat_id, now)
    await message.answer(format_list("На ближайшие 7 дней", deadlines, user.tz, now))


async def own_deadline(db: Storage, chat_id: int, args: str | None) -> Deadline:
    deadline = await db.get_deadline(parse_id(args or ""))
    if deadline is None or deadline.user_id != chat_id:
        raise CommandError("Такого дедлайна нет, номера можно посмотреть в /list.")
    return deadline


async def apply_action(
    db: Storage, chat_id: int, action: str, args: str | None, now: datetime
) -> str:
    try:
        deadline = await own_deadline(db, chat_id, args)
    except CommandError as error:
        return str(error)
    if action == "done":
        await db.mark_done(deadline, now)
        return f"Отметил как сданное: {deadline.title}"
    await db.delete_deadline(deadline.id)
    return f"Удалил: {deadline.title}"


@router.message(Command("done"))
async def done(message: Message, command: CommandObject, db: Storage, clock: Clock) -> None:
    await message.answer(await apply_action(db, message.chat.id, "done", command.args, clock()))


@router.message(Command("delete"))
async def delete(message: Message, command: CommandObject, db: Storage, clock: Clock) -> None:
    await message.answer(await apply_action(db, message.chat.id, "delete", command.args, clock()))


@router.callback_query(DeadlineAction.filter(F.action.in_({"done", "delete"})))
async def deadline_button(
    callback: CallbackQuery, callback_data: DeadlineAction, db: Storage, clock: Clock
) -> None:
    text = await apply_action(
        db,
        callback.message.chat.id,
        callback_data.action,
        str(callback_data.deadline_id),
        clock(),
    )
    await callback.message.edit_text(text)
    await callback.answer()


@router.message(Command("edit"))
async def edit(
    message: Message, command: CommandObject, db: Storage, settings: Settings, clock: Clock
) -> None:
    user = await ensure_user(db, message.chat.id, settings)
    now = clock().astimezone(user.tz)
    try:
        changes = parse_edit(command.args or "", now)
        deadline = await own_deadline(db, user.chat_id, str(changes.deadline_id))
    except CommandError as error:
        await message.answer(str(error))
        return

    if changes.due_at is not None:
        deadline.due_at = changes.due_at
    if changes.priority is not None:
        deadline.priority = changes.priority
    await db.update_deadline(deadline)
    await message.answer("Обновил:\n" + format_deadline(deadline, user.tz, now))


@router.message(Command("morning"))
async def morning(
    message: Message, command: CommandObject, db: Storage, settings: Settings
) -> None:
    user = await ensure_user(db, message.chat.id, settings)
    try:
        user.morning_at = parse_morning(command.args or "")
    except CommandError as error:
        await message.answer(str(error))
        return
    await db.save_user(user)
    if user.morning_at is None:
        await message.answer("Утреннюю сводку отключил.")
    else:
        await message.answer(
            f"Буду присылать сводку на неделю каждый день в {user.morning_at:%H:%M}."
        )


async def import_and_reply(
    message: Message,
    data: bytes,
    db: Storage,
    settings: Settings,
    clock: Clock,
    only_deadlines: bool = False,
) -> None:
    user = await ensure_user(db, message.chat.id, settings)
    try:
        result = await import_calendar(db, user, data, clock(), only_deadlines=only_deadlines)
    except CalendarError as error:
        await message.answer(f"Не получилось: {error}.")
        return
    await message.answer(result.message())


@router.message(Command("import"))
async def import_command(
    message: Message,
    command: CommandObject,
    db: Storage,
    settings: Settings,
    clock: Clock,
    fetch: Fetch,
) -> None:
    raw_url, only_deadlines = split_import_args(command.args or "")
    try:
        url = normalize_url(raw_url)
        data = await fetch(url)
    except ValueError as error:
        await message.answer(f"Не получилось: {error}.\nИли просто пришли файл .ics в чат.")
        return
    except Exception:
        await message.answer("Не смог скачать календарь по этой ссылке.")
        return
    await import_and_reply(message, data, db, settings, clock, only_deadlines)


@router.message(F.document.file_name.lower().endswith(".ics"))
async def import_file(
    message: Message, bot: Bot, db: Storage, settings: Settings, clock: Clock
) -> None:
    buffer = BytesIO()
    await bot.download(message.document, destination=buffer)
    await import_and_reply(message, buffer.getvalue(), db, settings, clock)


@router.message(Command("subscribe"))
async def subscribe(
    message: Message,
    command: CommandObject,
    db: Storage,
    settings: Settings,
    clock: Clock,
    fetch: Fetch,
) -> None:
    user = await ensure_user(db, message.chat.id, settings)
    raw_url, only_deadlines = split_import_args(command.args or "")
    try:
        url = normalize_url(raw_url)
    except ValueError as error:
        await message.answer(f"Не получилось: {error}.")
        return

    subscription = await db.add_subscription(user.chat_id, url, only_deadlines)
    try:
        result = await sync_subscription(db, subscription, fetch, clock())
    except CalendarError as error:
        await db.delete_subscription(user.chat_id, subscription.id)
        await message.answer(f"Не получилось: {error}.")
        return
    except Exception:
        await db.delete_subscription(user.chat_id, subscription.id)
        await message.answer("Не смог скачать календарь по этой ссылке.")
        return
    await message.answer(
        f"Подписка №{subscription.id} оформлена. {result.message()}\n"
        "Буду проверять календарь раз в 6 часов."
    )


@router.message(Command("subscriptions"))
async def subscriptions(message: Message, db: Storage) -> None:
    found = await db.user_subscriptions(message.chat.id)
    if not found:
        await message.answer("Подписок нет. Добавить: /subscribe ссылка")
        return
    lines = [f"№{subscription.id} {subscription.url}" for subscription in found]
    await message.answer("Подписки:\n" + "\n".join(lines))


@router.message(Command("unsubscribe"))
async def unsubscribe(message: Message, command: CommandObject, db: Storage) -> None:
    try:
        subscription_id = parse_id(command.args or "")
    except CommandError:
        await message.answer("Нужен номер подписки из /subscriptions, например: /unsubscribe 1")
        return
    if await db.delete_subscription(message.chat.id, subscription_id):
        await message.answer("Отписался. Уже загруженные дедлайны остались.")
    else:
        await message.answer("Такой подписки нет.")


def settings_text(user: User) -> str:
    morning = f"{user.morning_at:%H:%M}" if user.morning_at else "выключена"
    reminders = "\n".join(
        f"  {OFFSET_LABELS[offset]}: {'выкл' if offset in user.muted else 'вкл'}"
        for offset in ALL_OFFSETS
    )
    return f"Часовой пояс: {user.timezone}\nУтренняя сводка: {morning}\nНапоминания:\n{reminders}"


@router.message(Command("settings"))
async def settings_command(message: Message, db: Storage, settings: Settings) -> None:
    user = await ensure_user(db, message.chat.id, settings)
    await message.answer(settings_text(user))


@router.message(Command("timezone"))
async def timezone_command(
    message: Message, command: CommandObject, db: Storage, settings: Settings
) -> None:
    user = await ensure_user(db, message.chat.id, settings)
    try:
        user.timezone = parse_timezone(command.args or "")
    except CommandError as error:
        await message.answer(str(error))
        return
    await db.save_user(user)
    await message.answer(f"Теперь показываю время по поясу {user.timezone}.")


async def change_muted(
    message: Message, args: str | None, db: Storage, settings: Settings, mute: bool
) -> None:
    user = await ensure_user(db, message.chat.id, settings)
    try:
        offsets = parse_offsets(args or "")
    except CommandError as error:
        await message.answer(str(error))
        return
    user.muted = user.muted | offsets if mute else user.muted - offsets
    await db.save_user(user)
    await message.answer(settings_text(user))


@router.message(Command("mute"))
async def mute(message: Message, command: CommandObject, db: Storage, settings: Settings) -> None:
    await change_muted(message, command.args, db, settings, mute=True)


@router.message(Command("unmute"))
async def unmute(message: Message, command: CommandObject, db: Storage, settings: Settings) -> None:
    await change_muted(message, command.args, db, settings, mute=False)


@router.message(Command("export"))
async def export(message: Message, db: Storage, settings: Settings, clock: Clock) -> None:
    user = await ensure_user(db, message.chat.id, settings)
    now = clock()
    deadlines = await db.upcoming(user.chat_id, now, limit=1000)
    if not deadlines:
        await message.answer("Выгружать нечего: будущих дедлайнов нет.")
        return
    data = export_calendar(deadlines, now)
    await message.answer_document(
        BufferedInputFile(data, filename="deadlines.ics"),
        caption=f"Дедлайнов в файле: {len(deadlines)}. Его можно открыть в любом календаре.",
    )


def stats_text(stats: DeadlineStats) -> str:
    if not stats.finished:
        return f"За последние 30 дней сроков не было. Впереди дедлайнов: {stats.upcoming}."
    share = round(100 * stats.on_time / stats.finished)
    return (
        "За последние 30 дней:\n"
        f"Сдано вовремя: {stats.on_time}\n"
        f"Сдано с опозданием: {stats.late}\n"
        f"Не сдано: {stats.missed}\n"
        f"Вовремя: {share}%\n\n"
        f"Впереди дедлайнов: {stats.upcoming}"
    )


@router.message(Command("stats"))
async def stats_command(message: Message, db: Storage, settings: Settings, clock: Clock) -> None:
    user = await ensure_user(db, message.chat.id, settings)
    now = clock()
    stats = await db.stats(user.chat_id, now - timedelta(days=30), now)
    await message.answer(stats_text(stats))


@router.errors()
async def on_error(event: ErrorEvent) -> None:
    log.exception("failed to handle update %s", event.update.update_id, exc_info=event.exception)
    message = event.update.message
    if message is not None:
        await message.answer("Что-то пошло не так. Попробуй ещё раз чуть позже.")
