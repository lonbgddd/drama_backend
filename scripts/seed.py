"""Seed demo data.   python -m scripts.seed [--reset]
Creates tables from the ORM if they do not exist (production should use sql/schema.sql)."""
import asyncio
import sys

from sqlalchemy import delete, func, select

from app.core.db import SessionLocal, engine
from app.models import (
    Base, Category, CheckinReward, Drama, DramaCategory, DramaPerson, DramaTag, Episode, Tag,
)

CHECKIN = [10, 15, 20, 25, 30, 40, 50]
CATS = [("Ngôn tình", "ngon-tinh"), ("Tổng tài", "tong-tai"), ("Xuyên không", "xuyen-khong"),
        ("Báo thù", "bao-thu"), ("Cổ trang", "co-trang")]
TAGS = [("Ngọt sủng", "ngot-sung"), ("Hào môn", "hao-mon"), ("Trọng sinh", "trong-sinh"),
        ("Hài hước", "hai-huoc"), ("Ngược tâm", "nguoc-tam"), ("Hợp đồng", "hop-dong")]

VIDEOS = [
    "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/ForBiggerBlazes.mp4",
    "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/ForBiggerEscapes.mp4",
    "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/ForBiggerFun.mp4",
    "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/ForBiggerJoyrides.mp4",
    "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/ForBiggerMeltdowns.mp4",
]

# title, slug, cats, tags, year, status, episodes, views, rating, hot, rec, banner, director, actors
DRAMAS = [
    ("Tổng Tài Cưng Chiều Tôi", "tong-tai-cung-chieu-toi", ["tong-tai", "ngon-tinh"], ["ngot-sung", "hao-mon"], 2025, "COMPLETED", 24, 982000, 9.1, True, True, 1, "Lâm Hạo", ["Tô Nhiễm", "Cố Thần"]),
    ("Trọng Sinh Báo Thù", "trong-sinh-bao-thu", ["bao-thu", "xuyen-khong"], ["trong-sinh", "nguoc-tam"], 2025, "ONGOING", 30, 1250000, 9.3, True, True, 2, "Trần Dạ", ["Diệp Tuyết", "Mạc Phàm"]),
    ("Hoàng Hậu Xuyên Không", "hoang-hau-xuyen-khong", ["co-trang", "xuyen-khong"], ["hai-huoc", "ngot-sung"], 2024, "COMPLETED", 28, 760000, 8.8, False, True, 3, "Bạch Vũ", ["Hạ Lam", "Tiêu Dật"]),
    ("Hôn Nhân Hợp Đồng", "hon-nhan-hop-dong", ["ngon-tinh", "tong-tai"], ["hop-dong", "hai-huoc"], 2026, "ONGOING", 20, 430000, 8.5, False, False, None, "Lâm Hạo", ["Lục Chi", "Giang Ngôn"]),
    ("Nữ Phụ Phản Công", "nu-phu-phan-cong", ["bao-thu", "ngon-tinh"], ["trong-sinh", "hai-huoc"], 2026, "ONGOING", 26, 610000, 8.9, True, False, None, "Trần Dạ", ["Thẩm Mạt", "Phó Hành"]),
    ("Thiếu Gia Giả Nghèo", "thieu-gia-gia-ngheo", ["tong-tai"], ["hao-mon", "hai-huoc"], 2026, "ONGOING", 22, 295000, 8.2, False, True, None, "Bạch Vũ", ["Kiều An", "Lý Hàn"]),
    ("Công Chúa Trở Lại", "cong-chua-tro-lai", ["co-trang", "bao-thu"], ["trong-sinh", "nguoc-tam"], 2024, "COMPLETED", 18, 520000, 8.7, False, False, None, "Bạch Vũ", ["Hàn Nguyệt", "Dương Tử"]),
    ("Tình Yêu Mùa Đông", "tinh-yeu-mua-dong", ["ngon-tinh"], ["ngot-sung", "nguoc-tam"], 2025, "COMPLETED", 16, 340000, 8.4, False, False, None, "Lâm Hạo", ["Bạch Lộ", "Chu Dương"]),
]

FREE_EPISODES = 5
UNLOCK_POINTS = 20
EP_SECONDS = 60


async def main(reset: bool) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as s:
        if reset:
            for m in (Episode, DramaPerson, DramaTag, DramaCategory, Drama, Tag, Category, CheckinReward):
                await s.execute(delete(m))
            await s.commit()
        if (await s.execute(select(func.count()).select_from(Drama))).scalar_one():
            print("Already seeded (use --reset to rebuild).")
            return

        s.add_all([CheckinReward(day=i + 1, points=p) for i, p in enumerate(CHECKIN)])
        cats = {slug: Category(name=n, slug=slug, sort_order=i) for i, (n, slug) in enumerate(CATS)}
        tags = {slug: Tag(name=n, slug=slug) for n, slug in TAGS}
        s.add_all([*cats.values(), *tags.values()])
        await s.flush()

        for i, (title, slug, cs, ts_, year, status, n_eps, views, rating, hot, rec, banner, director, actors) in enumerate(DRAMAS):
            d = Drama(
                title=title, slug=slug, description=f"{title} – bộ phim drama ngắn cực cuốn, mỗi tập chỉ 1 phút.",
                cover_vertical_url=f"https://picsum.photos/seed/{slug}-v/540/960",
                cover_horizontal_url=f"https://picsum.photos/seed/{slug}-h/960/540",
                release_year=year, status=status, total_episodes=n_eps, views_count=views,
                likes_count=views // 20, rating=rating, is_hot=hot, is_recommended=rec, banner_rank=banner,
            )
            s.add(d)
            await s.flush()
            s.add_all([DramaCategory(drama_id=d.id, category_id=cats[c].id) for c in cs])
            s.add_all([DramaTag(drama_id=d.id, tag_id=tags[t].id) for t in ts_])
            s.add(DramaPerson(drama_id=d.id, name=director, role="DIRECTOR"))
            s.add_all([DramaPerson(drama_id=d.id, name=a, role="ACTOR") for a in actors])
            for n in range(1, n_eps + 1):
                s.add(Episode(
                    drama_id=d.id, episode_number=n, title=f"Tập {n}",
                    video_url=VIDEOS[(i + n) % len(VIDEOS)], duration_seconds=EP_SECONDS,
                    thumbnail_url=f"https://picsum.photos/seed/{slug}-{n}/540/960",
                    is_free=n <= FREE_EPISODES, unlock_points=0 if n <= FREE_EPISODES else UNLOCK_POINTS,
                ))
        await s.commit()
        print(f"Seeded {len(DRAMAS)} dramas, {len(CATS)} categories, check-in rewards {CHECKIN}.")


async def run(reset: bool) -> None:
    try:
        await main(reset)
    finally:
        # Close pooled aiomysql connections while the event loop is still alive.
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run("--reset" in sys.argv))
