from dataclasses import dataclass, field


@dataclass
class FakeChat:
    id: int


@dataclass
class FakeMessage:
    text: str
    chat: FakeChat = field(default_factory=lambda: FakeChat(id=1))
    answers: list[str] = field(default_factory=list)

    async def answer(self, text: str, **kwargs) -> None:
        self.answers.append(text)
