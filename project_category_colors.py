"""One named palette shared by every project chart, schedule and report table."""
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

def normalize_category(value):
    text=''.join(c for c in unicodedata.normalize('NFD',str(value)) if not unicodedata.combining(c))
    return re.sub(r'\s+',' ',text.casefold()).strip()

@lru_cache(maxsize=1)
def category_palette():
    return json.loads(Path(__file__).with_name('data').joinpath('project_category_colors.json').read_text())

def category_color(name):
    palette=category_palette();target=normalize_category(name)
    return next((color for label,color in palette.items() if normalize_category(label)==target),'#667C8C')

def category_helpers():
    return Path(__file__).with_name('assets').joinpath('project_category_colors.js').read_text()
