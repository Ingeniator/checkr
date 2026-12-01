import re
import yaml
from pathlib import Path
from typing import Any
import structlog

logger = structlog.get_logger()

FRONTMATTER_REGEX = re.compile(r"^\s*---\s*\n(.*?)\n---", re.DOTALL | re.MULTILINE)

def extract_frontmatter_from_file(path: Path) -> dict[str, Any]:
    content = path.read_text(encoding="utf-8")
    return extract_frontmatter(content)

def extract_frontmatter(content: str) -> dict:
        match = FRONTMATTER_REGEX.search(content)
        if match:
            try:
                return yaml.safe_load(match.group(1)) or {}
            except yaml.YAMLError as e:
                logger.warning("frontmatter_parse_failed", exc_info=e)  # not the content: it is a whole file
                return {}
        return {}
    
def render_frontmatter(frontmatter: dict[str, Any]) -> str:
    yaml_str = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True).strip()
    return f"---\n{yaml_str}\n---"
