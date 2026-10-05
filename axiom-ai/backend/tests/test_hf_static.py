
from pathlib import Path

def test_frontend_and_task_assets_routes_do_not_conflict():
    source = Path("app/main.py").read_text(encoding="utf-8")
    assert 'app.mount("/assets"' in source
    assert 'app.mount("/task-assets"' in source
