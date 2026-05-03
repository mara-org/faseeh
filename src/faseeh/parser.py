from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Optional


@dataclass
class Node:
    tag: str
    attrs: dict[str, str]
    line: int
    text_parts: list[str] = field(default_factory=list)
    children: list["Node"] = field(default_factory=list)

    @property
    def text(self) -> str:
        own = " ".join(part.strip() for part in self.text_parts if part.strip())
        child_text = " ".join(child.text for child in self.children if child.text)
        return " ".join(part for part in [own, child_text] if part).strip()


class HtmlDocument(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("document", {}, 1)
        self.stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        node = Node(tag.lower(), {key.lower(): value or "" for key, value in attrs}, self.getpos()[0])
        self.stack[-1].children.append(node)
        if tag.lower() not in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta"}:
            self.stack.append(node)

    def handle_endtag(self, tag: str) -> None:
        clean = tag.lower()
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == clean:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.stack[-1].text_parts.append(data)


def parse_html(html: str) -> Node:
    parser = HtmlDocument()
    parser.feed(html)
    return parser.root


def walk(node: Node) -> list[Node]:
    nodes = [node]
    for child in node.children:
        nodes.extend(walk(child))
    return nodes
