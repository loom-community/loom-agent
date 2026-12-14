from pathlib import Path
from tempfile import TemporaryDirectory

from loom_agent import Config, PersonalApp

with TemporaryDirectory() as directory:
    app = PersonalApp(Config(data_dir=Path(directory)))
    claim_id = app.memory.add("user", "likes", "tea", source="explicit")
    print(app.memory.list())
    app.memory.forget(claim_id)
