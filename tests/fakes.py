from dataclasses import dataclass, field


@dataclass
class FakeChat:
    id: int


@dataclass
class FakeMessage:
    text: str
    chat: FakeChat = field(default_factory=lambda: FakeChat(id=1))
    answers: list[str] = field(default_factory=list)
    markups: list = field(default_factory=list)

    documents: list = field(default_factory=list)

    async def answer(self, text: str, reply_markup=None, **kwargs) -> None:
        self.answers.append(text)
        self.markups.append(reply_markup)

    async def answer_document(self, document, caption: str = "", **kwargs) -> None:
        self.documents.append(document)
        self.answers.append(caption)


@dataclass
class FakeCallbackMessage:
    chat: FakeChat = field(default_factory=lambda: FakeChat(id=1))
    text: str = ""

    async def edit_text(self, text: str, **kwargs) -> None:
        self.text = text


@dataclass
class FakeCallback:
    message: FakeCallbackMessage = field(default_factory=FakeCallbackMessage)
    answered: bool = False

    async def answer(self, *args, **kwargs) -> None:
        self.answered = True


class Outbox:
    def __init__(self, fail: bool = False) -> None:
        self.messages: list[tuple[int, str]] = []
        self.fail = fail

    async def __call__(self, chat_id: int, text: str) -> None:
        if self.fail:
            raise ConnectionError("telegram is down")
        self.messages.append((chat_id, text))
