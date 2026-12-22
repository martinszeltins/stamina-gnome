"""A small INI file reader/writer with Windows ``GetPrivateProfileString`` semantics.

Section and key names are case-insensitive, the first occurrence of a
duplicated key wins, and values are stripped of surrounding whitespace.
The original letter case and order are kept when the file is written back.
"""

from pathlib import Path


class IniFile:
    def __init__(self) -> None:
        # lower-case section -> (section name, {lower-case key -> (key name, value)})
        self._sections: dict[str, tuple[str, dict[str, tuple[str, str]]]] = {}

    @classmethod
    def load(cls, path: Path, legacy_encoding: str = "cp1252") -> "IniFile":
        """Read a UTF-8 file, or a file written by the original Windows program."""
        ini = cls()
        if path.is_file():
            raw = path.read_bytes()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = raw.decode(legacy_encoding, errors="replace")
            ini.parse(text)
        return ini

    def parse(self, text: str) -> None:
        section = None
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line or line.startswith(";"):
                continue
            if line.startswith("[") and line.endswith("]"):
                section = self._ensure_section(line[1:-1].strip())
                continue
            if section is None or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            section.setdefault(key.lower(), (key, value.strip()))

    def sections(self) -> list[str]:
        return [name for name, _keys in self._sections.values()]

    def items(self, section: str) -> list[tuple[str, str]]:
        _name, keys = self._sections.get(section.lower(), ("", {}))
        return list(keys.values())

    def get(self, section: str, key: str, default: str | None = None) -> str | None:
        _name, keys = self._sections.get(section.lower(), ("", {}))
        _key, value = keys.get(key.lower(), (key, default))
        return value

    def get_int(self, section: str, key: str, default: int) -> int:
        value = self.get(section, key)
        try:
            return int(value) if value is not None else default
        except ValueError:
            return default

    def set(self, section: str, key: str, value: str | int) -> None:
        keys = self._ensure_section(section)
        name, _old = keys.get(key.lower(), (key, ""))
        keys[key.lower()] = (name, str(value))

    def save(self, path: Path) -> None:
        lines = []
        for name, keys in self._sections.values():
            lines.append(f"[{name}]")
            lines.extend(f"{key}={value}" for key, value in keys.values())
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _ensure_section(self, name: str) -> dict[str, tuple[str, str]]:
        return self._sections.setdefault(name.lower(), (name, {}))[1]
