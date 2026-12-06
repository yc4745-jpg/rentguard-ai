from pathlib import Path


def test_cloud_run_image_includes_hpd_snapshots() -> None:
    dockerfile = Path("Dockerfile").read_text(encoding="utf-8")
    assert "COPY data/snapshots ./data/snapshots" in dockerfile
