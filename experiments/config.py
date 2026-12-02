"""Cấu hình thực nghiệm dùng chung (một nơi duy nhất để báo cáo dẫn lại)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RESULTS = ROOT / "results"

CLASSIC = ["nrp1", "nrp2", "nrp3", "nrp4", "nrp5"]
REALISTIC = [f"nrp-{p}{i}" for p in "egm" for i in range(1, 5)]
ALL_INSTANCES = CLASSIC + REALISTIC

N_RUNS = 30          # số lần chạy độc lập mỗi cấu hình
N_EVAL = 20_000      # ngân sách đánh giá hàm mục tiêu cho mọi thuật toán ngẫu nhiên
ILP_TIME_LIMIT = 3600  # giây, cho RQ1/RQ3


def instance_path(name: str) -> Path:
    if name.startswith("demo"):
        return DATA / "demo" / f"{name}.json"
    sub = "classic" if name in CLASSIC else "realistic"
    return DATA / sub / f"{name}.txt"


def safe(name: str) -> str:
    return name.replace("/", "_")
