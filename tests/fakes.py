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

    async def answer(self, text: str, reply_markup=None, **kwargs) -> None:
        self.answers.append(text)
        self.markups.append(reply_markup)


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
