import os

from loom_agent.config import Config
from loom_agent.scheduler import _signature


def test_content_change_with_identical_metadata(tmp_path):
    path = tmp_path / 'watch.md'
    config = Config(data_dir=tmp_path, sources={'local_files': True}, local_files=[path.name])
    path.write_bytes(b'first')
    stat = path.stat()
    before = _signature(config)
    path.write_bytes(b'other')
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert path.stat().st_mtime_ns == stat.st_mtime_ns
    assert _signature(config) != before
