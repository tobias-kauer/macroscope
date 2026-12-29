import json, os
from pathlib import Path

def load_config():
    return json.loads(Path(os.environ.get('EXHIBITION_CONFIG', Path(__file__).with_name('config.json'))).read_text())
