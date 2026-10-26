
from pathlib import Path

def test_frontend_and_task_assets_routes_do_not_conflict():
    source = Path("app/main.py").read_text(encoding="utf-8")
    assert 'app.mount("/assets"' in source
    assert 'app.mount("/task-assets"' in source


def test_spa_entry_point_is_not_cached_between_deploys():
    source = Path("app/main.py").read_text(encoding="utf-8")
    assert '"Cache-Control": "no-cache, no-store, must-revalidate"' in source
    assert "return frontend_index_response()" in source
