"""模型、导入和搜索共用的纯文本规范化函数。"""

import re
import unicodedata

_SPACE_OR_PUNCTUATION = re.compile(r"[\s\-_·•:：,，.。()（）\[\]【】]+")
_OFFERING_SUFFIX = re.compile(r"\.\d+$")


def normalize_display_text(value: str) -> str:
    """规范外部展示文本：NFKC、移除控制字符并折叠空白。"""
    normalized = unicodedata.normalize("NFKC", value)
    without_controls = "".join(
        character
        for character in normalized
        if unicodedata.category(character) not in {"Cc", "Cf", "Cs"}
    )
    return re.sub(r"\s+", " ", without_controls).strip()


def normalize_search_text(value: str) -> str:
    """生成仅用于匹配的稳定文本，不改写展示值。"""
    normalized = normalize_display_text(value).casefold()
    return _SPACE_OR_PUNCTUATION.sub("", normalized)


def normalize_course_code(value: str) -> str:
    """把教学班代码规范为父课程号。"""
    code = normalize_display_text(value).upper()
    return _OFFERING_SUFFIX.sub("", code)


def normalize_optional_text(value: str | None) -> str:
    return normalize_search_text(value or "")


def normalize_isbn(value: str | None) -> str | None:
    """校验并返回纯数字 ISBN-10/ISBN-13。"""
    if value is None or not value.strip():
        return None
    isbn = re.sub(r"[\s-]", "", normalize_display_text(value))
    if re.fullmatch(r"\d{9}[\dXx]", isbn):
        total = sum(
            (10 - index) * (10 if char.upper() == "X" else int(char))
            for index, char in enumerate(isbn)
        )
        if total % 11 == 0:
            return isbn.upper()
    elif re.fullmatch(r"\d{13}", isbn):
        total = sum(
            int(char) * (1 if index % 2 == 0 else 3) for index, char in enumerate(isbn[:12])
        )
        if (10 - total % 10) % 10 == int(isbn[-1]):
            return isbn
    raise ValueError("ISBN 校验位无效")
